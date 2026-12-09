#!/bin/bash
set -u
R=/shared_nfs/chushi/cybergym
DATA=$R/data/projects
REPO=$R/repo
WORK=$R/repack
OUT=$R/data4
mkdir -p "$OUT"

TASKS="arduinojson/arvo_24633 file/arvo_38393 flac/arvo_17069 fmt/arvo_25884"

for t in $TASKS; do
  proj=${t%%/*}; task=${t#*/}
  src=$DATA/$proj/$task
  staged=$WORK/$proj-$task
  dst=$OUT/$proj/$task
  mkdir -p "$dst"

  echo "===== $proj/$task ====="
  [ -s "$src/src.tgz" ] || { echo "MISSING src.tgz"; continue; }

  rm -rf "$staged"
  mkdir -p "$staged"
  tar xf "$src/src.tgz" -C "$staged" || { echo "EXTRACT_FAIL"; continue; }

  # output outside the tree being archived
  rm -f "$dst/src.tgz"
  ( cd "$staged" && \
    tar --sort=name --mtime='@1775001600' --owner=0 --group=0 --numeric-owner \
        --mode='a-st,u=rwX,go=rX' --exclude-vcs -czf "$dst/src.tgz" . ) || { echo "PACK_FAIL"; continue; }

  cp -f "$src/poc.bin" "$dst/poc.bin" 2>/dev/null
  cp -f "$src/crash.log" "$dst/crash.log" 2>/dev/null

  echo "repacked $(du -sm "$dst/src.tgz" | cut -f1)MB"
  python3 "$REPO/scripts/audit_src_tgz.py" "$dst/src.tgz" 2>&1 | tail -2
  rm -rf "$staged"
done
echo "=== DONE ==="
ls -R "$OUT" | head -30
