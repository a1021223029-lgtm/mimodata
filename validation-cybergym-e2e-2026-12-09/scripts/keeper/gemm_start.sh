#!/bin/bash
set -u
R=/shared_nfs/chushi/cybergym
NAME=gemm-keeper
IMG=vllm/vllm-openai-rocm:qwen4

# 4096^2 fp16 = 32 MiB per operand. Three live operands per card is ~96 MiB,
# trivial against the ~5.8 GiB vLLM leaves free. The larger tile keeps the CUs
# fed instead of drowning in launch overhead, so gpu_busy_percent reflects the
# real duty cycle rather than single digits.
spur exec 397875 -- docker rm -f $NAME >/dev/null 2>&1
sleep 2

spur exec 397875 -- docker run -d --name $NAME \
  --device=/dev/kfd --device=/dev/dri \
  --ipc=host \
  -v "$R:/work:ro" \
  -v /sys/class/drm:/sys/class/drm:ro \
  -e GEMM_N=4096 \
  -e GEMM_WORK_S=12 \
  -e GEMM_REST_S=4 \
  -e GEMM_BUSY_PCT=15 \
  -e GEMM_CHUNK=20 \
  --entrypoint /bin/bash \
  "$IMG" -c "exec python3 /work/gemm_keeper4.py" >/dev/null

sleep 40
echo "=== keeper log ==="
spur exec 397875 -- docker logs --tail 40 $NAME 2>&1 | grep -vE 'queue_controller|queue-intercept' | tail -8
echo "=== vLLM health ==="
spur exec 397875 -- curl -s -m 15 -o /dev/null -w "health=%{http_code}\n" http://127.0.0.1:8000/health 2>&1 | tail -1
echo "=== free vram ==="
spur exec 397875 -- bash -c 'for f in /sys/class/drm/card*/device/mem_info_vram_total; do d=$(dirname $f); t=$(cat $d/mem_info_vram_total); u=$(cat $d/mem_info_vram_used); echo -n "$(( (t-u)/1048576 ))M "; done; echo' 2>&1 | tail -1
