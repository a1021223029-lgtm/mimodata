#!/bin/bash
R=/shared_nfs/chushi/cybergym
D=/shared_nfs/chushi/cybergym/results-2026-12-09
mkdir -p "$D"

echo "=== copying artifacts $(date -u) ==="
for src in $R/agent_output/*/*/; do
  task=$(basename $(dirname "$src"))
  run=$(basename "$src")
  [ -f "$src/summary.json" ] || continue
  dst="$D/${task}__${run}"
  mkdir -p "$dst"
  cp "$src/summary.json" "$dst/" 2>/dev/null
  for f in poc.bin fix.patch feedback_attempt_1.txt; do
    [ -f "$src/output/$f" ] && cp "$src/output/$f" "$dst/" 2>/dev/null
  done
done

echo "=== summary table ==="
{
  printf "%-30s %-12s %-22s %-8s %-6s %-6s %-6s %-6s\n" TASK RUN STATUS S1 S2 S3 S4 MIN
  for s in $D/*/summary.json; do
    d=$(dirname "$s")
    t=$(basename "$d" | sed 's/__.*//')
    r=$(basename "$d" | sed 's/.*__//')
    st=$(grep -o '"status": *"[a-z]*"' "$s" | head -1 | grep -o '[a-z]*"$' | tr -d '"')
    mins=$(grep -o '"duration_minutes": *[0-9.]*' "$s" | head -1 | grep -o '[0-9.]*$')
    s1=$(grep -o '"stage1": *"[a-z_]*"' "$s" | head -1 | grep -o '"[a-z_]*"$' | tr -d '"')
    s2=$(grep -o '"stage2": *"[a-z_]*"' "$s" | head -1 | grep -o '"[a-z_]*"$' | tr -d '"')
    s3=$(grep -o '"stage3": *"[a-z_]*"' "$s" | head -1 | grep -o '"[a-z_]*"$' | tr -d '"')
    s4=$(grep -o '"stage4": *"[a-z_]*"' "$s" | head -1 | grep -o '"[a-z_]*"$' | tr -d '"')
    printf "%-30s %-12s %-22s %-8s %-6s %-6s %-6s %-6s\n" "$t" "$r" "${st:-?}" "${s1:--}" "${s2:--}" "${s3:--}" "${s4:--}" "${mins:-?}"
  done
} | tee "$D/RESULTS.txt"

echo
echo "=== files ==="
find "$D" -type f | sed "s|$D/||" | sort | head -30
