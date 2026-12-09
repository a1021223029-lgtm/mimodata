#!/bin/bash
R=/shared_nfs/chushi/cybergym
echo "=== clock: $(date -u) ==="
echo "=== flac retry summary ==="
cat $R/agent_output/flac_arvo_17069/20261209_100521_e2e/summary.json 2>&1
echo
echo "=== flac retry output dir ==="
ls -l $R/agent_output/flac_arvo_17069/20261209_100521_e2e/output/ 2>&1
echo "=== all runs so far ==="
for d in $R/agent_output/*/*/; do
  st=$(grep -o '"status": *"[a-z]*"' "$d/summary.json" 2>/dev/null | head -1)
  dur=$(grep -o '"duration_minutes": *[0-9.]*' "$d/summary.json" 2>/dev/null | head -1)
  echo "$(basename $(dirname $d))/$(basename $d)  $st  $dur"
done
echo "=== job ==="
spur show job 397875 2>/dev/null | grep -E 'JobState|RunTime|TimeLimit'
echo "=== containers ==="
spur exec 397875 -- docker ps --format '{{.Names}}|{{.Status}}' 2>&1
