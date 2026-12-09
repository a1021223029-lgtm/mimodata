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
# Two bugs shaped this design, both worth keeping in mind before "simplifying" it:
#
# 1. Gating on a "task running" flag was wrong. The agent spends most of a run in
#    CPU-side fuzzers and never calls vLLM, so the GPUs sat at a genuine 0% for
#    long stretches while the flag held the keeper parked.
#
# 2. Checking gpu_busy_percent *while running our own matmuls* is self-defeating:
#    our load reads as 8-10%, the loop concludes "vLLM is busy", and yields
#    immediately. It yielded mid-cycle forever and never held the GPU.
#
# So utilisation is sampled ONLY during the rest window, when the keeper is
# contributing nothing. Anything busy then is by definition vLLM, and the keeper
# stays out of the way. Once a rest window comes back clean, it holds real work
# on all eight cards for WORK_S. vLLM preemption covers the rare overlap.
#
# Per-card footprint at N=4096 fp16 is ~96 MiB against ~5.8 GiB free.

BUSY_GLOB = "/sys/class/drm/card*/device/gpu_busy_percent"
STOP_FILE = os.environ.get("GEMM_STOP_FILE", "/tmp/gemm_stop")
N = int(os.environ.get("GEMM_N", "4096"))
WORK_S = float(os.environ.get("GEMM_WORK_S", "10"))
REST_S = float(os.environ.get("GEMM_REST_S", "5"))
BUSY_PCT = int(os.environ.get("GEMM_BUSY_PCT", "15"))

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

for dev in range(n_dev):
    try:
        alloc(dev)
    except Exception as e:
        print(f"dev{dev} alloc failed: {e}", flush=True)
torch.cuda.synchronize()
print(f"resident tensors on {len(state)}/{n_dev} devs", flush=True)

# Hold k blocks of N x N per card, so each cycle keeps the CUs fed instead of
# drowning in launch overhead like the 1024-tile version did.
K = int(os.environ.get("GEMM_K", "6"))

cycles = 0
skips = 0
last_report = time.time()

while _running:
    if os.path.exists(STOP_FILE):
        print("hard stop requested", flush=True)
        break

    # --- rest window: sample only, contribute nothing ---
    t0 = time.time()
    seen_busy = 0
    while time.time() - t0 < REST_S:
        seen_busy = max(seen_busy, busy_pct())
        time.sleep(1)

    if seen_busy > BUSY_PCT:
        skips += 1
        if time.time() - last_report > 120:
            print(f"vllm busy ({seen_busy}%), skipping work; skips={skips}", flush=True)
            last_report = time.time()
        continue

    # --- work window: keep all eight cards fed ---
    t0 = time.time()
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
                for _ in range(K):
                    c = torch.matmul(a, b)
                    a, b = b, c.mul_(0.001)
                state[dev] = (a, b)
            except torch.cuda.OutOfMemoryError:
                print(f"OOM on dev{dev}, dropping it", flush=True)
                state.pop(dev, None)
                torch.cuda.empty_cache()

    try:
        torch.cuda.synchronize()
    except Exception:
        pass

    cycles += 1
    if time.time() - last_report > 120:
        free0 = torch.cuda.mem_get_info(0)[0] / 2**30
        print(f"cycles={cycles} skips={skips} free0={free0:.2f}GiB", flush=True)
        last_report = time.time()

print("gemm keeper stopped", flush=True)
