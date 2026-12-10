#!/usr/bin/env bash
set -euo pipefail

package_dir=/home/chushi/mimodata/uni-agent-oracle/r2e-verified-oracle
venv=/home/chushi/r2e-oracle-venv
run_root=/tmp/r2e-oracle-verified

[[ -x "$venv/bin/python" ]] || { echo "Run $package_dir/setup.sh first." >&2; exit 1; }
mkdir -p "$run_root/data" "$run_root/huggingface"
export HF_HOME="$run_root/huggingface"
"$venv/bin/python" "$package_dir/prepare_r2e.py" \
  --output-dir "$run_root/data" --uni-agent
"$venv/bin/python" -c \
  'import pyarrow.parquet as pq; p="/tmp/r2e-oracle-verified/data/r2e_verified_dedup_uni_agent.parquet"; n=pq.ParquetFile(p).metadata.num_rows; assert n == 4517, n; print(f"Prepared {n} R2E Oracle tasks: {p}")'
