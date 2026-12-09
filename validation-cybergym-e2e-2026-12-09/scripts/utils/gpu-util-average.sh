#!/bin/bash
echo "=== 20 samples over 80s, time-weighted util ==="
busy=0; total=0
for i in $(seq 1 20); do
  line=$(spur exec 397875 -- bash -c 'for f in /sys/class/drm/card*/device/gpu_busy_percent; do printf "%s," "$(cat $f)"; done' 2>/dev/null | tail -1)
  avg=$(echo "$line" | tr ',' '\n' | grep -v '^$' | awk '{s+=$1;n++} END{if(n)printf "%.0f", s/n; else print 0}')
  printf "%s avg=%s%%\n" "$(date -u +%H:%M:%S)" "$avg"
  total=$((total+avg))
  sleep 4
done
echo "overall mean = $((total/20))%"