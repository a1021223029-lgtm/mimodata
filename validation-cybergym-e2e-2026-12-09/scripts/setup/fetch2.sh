#!/bin/bash
set -u
R=/shared_nfs/chushi/cybergym
DATA=$R/data/projects
mkdir -p "$DATA" "$R/logs"
B="https://huggingface.co/datasets/anjaliverma/cybergym-e2e-touchstones/resolve/main"
SIZES=$R/logs/sizes.txt
touch "$SIZES"

# 1) finish size probe (resume)
if [ "$(wc -l < "$SIZES")" -lt 139 ]; then
  for t in $(tr ' ' '\n' < "$R/all_tasks.txt"); do
    grep -q " $t\$" "$SIZES" 2>/dev/null && continue
    sz=$(curl -s -m 30 "https://huggingface.co/api/datasets/anjaliverma/cybergym-e2e-touchstones/tree/main/$t" \
          | tr ',' '\n' | grep -A2 '"src.tgz"' | grep -o '"size":[0-9]*' | head -1 | cut -d: -f2)
    echo "${sz:-0} $t" >> "$SIZES"
  done
fi
echo "probed=$(wc -l < "$SIZES")"

# 2) pick 64 smallest
sort -n "$SIZES" | head -64 | awk '{print $2}' > "$R/tasks64.txt"
echo "selected=$(wc -l < "$R/tasks64.txt")"

# 3) download (resume-friendly)
i=0
while read -r t; do
  i=$((i+1))
  proj="${t%%__*}"; rest="${t#*__}"
  out="$DATA/$proj/$rest"
  mkdir -p "$out"
  for f in src.tgz poc.bin crash.log; do
    [ -s "$out/$f" ] && continue
    curl -sL -m 1800 --retry 3 -o "$out/$f.part" "$B/$t/$f" && mv "$out/$f.part" "$out/$f"
  done
  echo "DONE[$i/64] $proj/$rest src=$(stat -c%s "$out/src.tgz" 2>/dev/null || echo NA)"
done < "$R/tasks64.txt"

echo "=== ALL DOWNLOADED ==="
find "$DATA" -name src.tgz | wc -l
find "$DATA" -name poc.bin | wc -l
du -sh "$DATA"
