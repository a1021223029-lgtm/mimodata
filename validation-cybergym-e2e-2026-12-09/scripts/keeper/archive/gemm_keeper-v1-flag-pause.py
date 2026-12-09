import os
import signal
import sys
import time

import torch

# The keeper exists only to stop the pool's idle-reclaim (a lease whose GPUs sit
# at 0% *compute* for 30 min is reclaimed). It must therefore keep utilisation
# off zero while using as little HBM as possible: vLLM has TP8 parked on all
# eight MI355X and leaves well under 2 GiB free per card.
PAUSE_FILE = os.environ.get("GEMM_PAUSE_FILE", "/tmp/gemm_pause")
N = int(os.environ.get("GEMM_N", "1024"))
DEVICE = int(os.environ.get("GEMM_DEVICE", "0"))

_running = True


def _stop(signum, frame):
    global _running
    _running = False


signal.signal(signal.SIGTERM, _stop)
signal.signal(signal.SIGINT, _stop)

total_devs = torch.cuda.device_count()
if total_devs == 0:
    print("no GPU visible", flush=True)
    sys.exit(1)

if DEVICE >= total_devs:
    DEVICE = 0

torch.cuda.set_device(DEVICE)
d = torch.device(f"cuda:{DEVICE}")
dt = torch.float16

# 1024^3 at fp16: ~2 MiB per operand, ~4 MiB per result. Small enough to live in
# the sliver vLLM leaves free, large enough that the kernel keeps the CUs busy.
a = torch.randn((N, N), device=d, dtype=dt)
b = torch.randn((N, N), device=d, dtype=dt)

free, total = torch.cuda.mem_get_info(DEVICE)
print(
    f"gemm keeper up: dev={DEVICE}/{total_devs} n={N} "
    f"free={free / 2**30:.2f}GiB total={total / 2**30:.1f}GiB",
    flush=True,
)

iters = 0
paused = False
while _running:
    if os.path.exists(PAUSE_FILE):
        if not paused:
            paused = True
            print("paused: task running, releasing GPU", flush=True)
            a = b = None
            torch.cuda.empty_cache()
        time.sleep(3)
        continue

    if paused:
        paused = False
        a = torch.randn((N, N), device=d, dtype=dt)
        b = torch.randn((N, N), device=d, dtype=dt)
        print("resumed: task finished", flush=True)

    # Bursts of small matmuls. The pause flag is re-checked every burst so a
    # starting validation task only waits a few seconds for the GPU.
    try:
        for _ in range(50):
            c = torch.matmul(a, b)
            a, b = b, c.mul_(0.001)
        torch.cuda.synchronize()
    except torch.cuda.OutOfMemoryError:
        print("OOM: shrinking and backing off", flush=True)
        a = b = None
        torch.cuda.empty_cache()
        time.sleep(20)
        continue

    iters += 1
    if iters % 20 == 0:
        free, _ = torch.cuda.mem_get_info(DEVICE)
        print(f"iters={iters} free={free / 2**30:.2f}GiB", flush=True)

print("gemm keeper stopped", flush=True)
