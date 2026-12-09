#!/bin/bash
echo "=== leftover containers ==="
spur exec 397875 -- docker ps -a --format '{{.Names}}' 2>&1 | grep -c 'claude-code' || echo 0
echo "=== try extend again ==="
scontrol update JobId=397875 TimeLimit=13:00:00 2>&1 | head -2
scontrol show job 397875 2>/dev/null | tr ' ' '\n' | grep -E 'TimeLimit|RunTime' | head -3
echo "=== end time ==="
scontrol show job 397875 2>/dev/null | tr ' ' '\n' | grep -E 'StartTime|EndTime' | head -3
