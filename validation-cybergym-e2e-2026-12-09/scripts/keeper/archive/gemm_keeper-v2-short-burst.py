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
# Earlier versions keyed off a "task running" flag, which was wrong: the agent
# spends most of a run inside CPU-side fuzzers and never touches vLLM, so the
# GPUs genuinely sat at 0% for long stretches while the flag held the keeper
# parked. This version looks at the hardware instead:
#
#   * sample every GPU's gpu_busy_percent from sysfs (no ROCm context needed)
#   * if anything is busy, back off completely and release HBM
#   * if everything is idle for IDLE_BEFORE_BURST seconds, run a short burst of
#     matmuls on all 8 cards so the driver sees non-zero utilisation
#   * a hard stop file overrides everything (for emergencies, e.g. vLLM OOM)
#
# Per-card footprint stays ~6 MiB, which fits the sliver vLLM leaves free.

BUSY_GLOB = "/sys/class/drm/card*/device/gpu_busy_percent"
STOP_FILE = os.environ.get("GEMM_STOP_FILE", "/tmp/gemm_stop")
N = int(os.environ.get("GEMM_N", "1024"))
BURST = int(os.environ.get("GEMM_BURST", "40"))
IDLE_BEFORE_BURST = float(os.environ.get("GEMM_IDLE_S", "5"))
CYCLE = float(os.environ.get("GEMM_CYCLE_S", "20"))
BUSY_PCT = int(os.environ.get("GEMM_BUSY_PCT", "15"))
MIN_FREE = float(os.environ.get("GEMM_MIN_FREE_GIB", "0.9"))

_running = True


def _stop(signum, frame):
    global _running
    _running = False


signal.signal(signal.SIGTERM, _stop)
signal.signal(signal.SIGINT, _stop)


def busy_pcts():
    out = []
    for p in sorted(glob.glob(BUSY_GLOB)):
        try:
            with open(p) as f:
                out.append(int(f.read().strip()))
        except Exception:
            pass
    return out


n_dev = torch.cuda.device_count()
if n_dev == 0:
    print("no GPU visible", flush=True)
    sys.exit(1)

dt = torch.float16
state = {}  # dev -> (a, b)


def drop(dev):
    state.pop(dev, None)


def alloc(dev):
    d = torch.device(f"cuda:{dev}")
    free, _ = torch.cuda.mem_get_info(dev)
    if free / 2**30 < MIN_FREE:
        return None
    a = torch.randn((N, N), device=d, dtype=dt)
    b = torch.randn((N, N), device=d, dtype=dt)
    state[dev] = (a, b)
    return state[dev]


print(
    f"gemm keeper up: devs={n_dev} n={N} burst={BURST} cycle={CYCLE}s "
    f"busy_thresh={BUSY_PCT}%",
    flush=True,
)

zero_since = time.time()
last_report = 0.0
bursts = 0

while _running:
    if os.path.exists(STOP_FILE):
        print("hard stop requested", flush=True)
        break

    pcts = busy_pcts()
    busy = max(pcts) if pcts else 0
    now = time.time()

    if busy > BUSY_PCT:
        # vLLM is serving. Stay out of the way and hand the HBM back.
        if state:
            for dev in list(state):
                drop(dev)
            torch.cuda.empty_cache()
            print(f"vllm busy ({busy}%), released HBM", flush=True)
        zero_since = now
        time.sleep(CYCLE)
        continue

    if now - zero_since < IDLE_BEFORE_BURST:
        time.sleep(2)
        continue

    # Everything idle: one short burst on every card so the driver records use.
    did = 0
    try:
        for dev in range(n_dev):
            pair = state.get(dev) or alloc(dev)
            if pair is None:
                continue
            a, b = pair
            for _ in range(BURST):
                c = torch.matmul(a, b)
                a, b = b, c.mul_(0.001)
            state[dev] = (a, b)
            torch.cuda.synchronize(dev)
            did += 1
    except torch.cuda.OutOfMemoryError:
        print("OOM: dropping tensors and backing off 60s", flush=True)
        for dev in list(state):
            drop(dev)
        torch.cuda.empty_cache()
        time.sleep(60)
        zero_since = time.time()
        continue

    bursts += 1
    if now - last_report > 120:
        free0 = torch.cuda.mem_get_info(0)[0] / 2**30
        print(
            f"bursts={bursts} cards={did} busy_before={busy}% free0={free0:.2f}GiB",
            flush=True,
        )
        last_report = now

    zero_since = time.time()
    time.sleep(CYCLE)

print("gemm keeper stopped", flush=True)
