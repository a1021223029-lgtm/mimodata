#!/bin/bash
echo "=== 30 samples, 2s apart: per-card busy% and count of busy cards ==="
for i in $(seq 1 15); do
  vals=$(spur exec 397875 -- bash -c 'cat /sys/class/drm/card*/device/gpu_busy_percent 2>/dev/null' | tr -d '\r')
  line=$(echo "$vals" | tr '\n' ',')
  n=$(echo "$vals" | grep -c -v '^0$')
  echo "$(date -u +%H:%M:%S) busy_cards=$n/8 [$line]"
  sleep 2
done
echo "=== keeper cycles ==="
spur exec 397875 -- docker logs --tail 200 gemm-keeper 2>&1 | grep -E 'cycles=|released|yielded' | tail -6
