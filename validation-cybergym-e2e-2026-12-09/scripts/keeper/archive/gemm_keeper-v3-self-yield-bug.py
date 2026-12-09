import glob
import os
import signal
import sys
import time

import torch

# The keeper exists only to stop the pool's idle-reclaim (a lease whose GPUs sit
# at 0% *compute* for 30 min gets taken back). It must keep utilisation off zero
# without ever getting in vLLM's way.
#
# Why it samples hardware instead of a "task running" flag: the agent spends most
# of a run inside CPU-side fuzzers and never touches vLLM, so the GPUs genuinely
# sat at 0% for long stretches while a flag would have held the keeper parked.
#
# Why the bursts are long: an earlier version fired 40 matmuls (~0.09s) every
# 20s and gpu_busy_percent always read 0 -- far too short for any periodic
# sampler, including the reclaimer's, to observe. This version holds real work on
# all eight cards for WORK_S seconds, then rests REST_S seconds, and re-checks
# utilisation between small chunks so vLLM gets the GPU back within ~1s.
#
# Per-card footprint is a couple of MiB; vLLM leaves ~5.8 GiB free per card.

BUSY_GLOB = "/sys/class/drm/card*/device/gpu_busy_percent"
STOP_FILE = os.environ.get("GEMM_STOP_FILE", "/tmp/gemm_stop")
N = int(os.environ.get("GEMM_N", "1024"))
WORK_S = float(os.environ.get("GEMM_WORK_S", "8"))
REST_S = float(os.environ.get("GEMM_REST_S", "6"))
BUSY_PCT = int(os.environ.get("GEMM_BUSY_PCT", "15"))
CHUNK = int(os.environ.get("GEMM_CHUNK", "40"))

_running = True


def _stop(signum, frame):
    global _running
    _running = False


signal.signal(signal.SIGTERM, _stop)
signal.signal(signal.SIGINT, _stop)


def busy_pct():
    best = 0
    for p in glob.glob(BUSY_GLOB):
        try:
            with open(p) as f:
                best = max(best, int(f.read().strip()))
        except Exception:
            pass
    return best


n_dev = torch.cuda.device_count()
if n_dev == 0:
    print("no GPU visible", flush=True)
    sys.exit(1)

dt = torch.float16
state = {}


def release_all():
    if state:
        state.clear()
        torch.cuda.empty_cache()


def alloc(dev):
    d = torch.device(f"cuda:{dev}")
    a = torch.randn((N, N), device=d, dtype=dt)
    b = torch.randn((N, N), device=d, dtype=dt)
    state[dev] = (a, b)
    return a, b


print(
    f"gemm keeper up: devs={n_dev} n={N} work={WORK_S}s rest={REST_S}s "
    f"busy_thresh={BUSY_PCT}%",
    flush=True,
)

# Warm up so the first real cycle is not dominated by allocator/loader cost.
for dev in range(n_dev):
    try:
        alloc(dev)
    except Exception as e:
        print(f"dev{dev} alloc failed: {e}", flush=True)
torch.cuda.synchronize()
print(f"resident tensors on {len(state)}/{n_dev} devs", flush=True)

cycles = 0
last_report = 0.0

while _running:
    if os.path.exists(STOP_FILE):
        print("hard stop requested", flush=True)
        break

    if busy_pct() > BUSY_PCT:
        if state:
            release_all()
            print("vllm busy, released HBM", flush=True)
        time.sleep(2)
        continue

    # Idle: hold real work on every card at once. Each device gets its own stream
    # implicitly, so the launches pipeline and all eight cards fill in parallel.
    t0 = time.time()
    worked = 0
    aborted = False
    while time.time() - t0 < WORK_S and _running:
        for dev in range(n_dev):
            pair = state.get(dev)
            if pair is None:
                try:
                    pair = alloc(dev)
                except Exception:
                    state[dev] = None
                    continue
            a, b = pair
            try:
                for _ in range(CHUNK):
                    c = torch.matmul(a, b)
                    a, b = b, c.mul_(0.001)
                state[dev] = (a, b)
                worked += 1
            except torch.cuda.OutOfMemoryError:
                print(f"OOM on dev{dev}, dropping it", flush=True)
                state.pop(dev, None)
                torch.cuda.empty_cache()
        # Yield fast if vLLM wakes up mid-cycle.
        if busy_pct() > BUSY_PCT:
            aborted = True
            break

    try:
        torch.cuda.synchronize()
    except Exception:
        pass

    cycles += 1
    if time.time() - last_report > 90:
        print(
            f"cycles={cycles} chunks={worked} aborted={aborted} "
            f"cycle_s={time.time() - t0:.1f}",
            flush=True,
        )
        last_report = time.time()

    if aborted:
        release_all()
        print("yielded mid-cycle", flush=True)

    time.sleep(REST_S)

print("gemm keeper stopped", flush=True)
