#!/usr/bin/env bash
set -euo pipefail

mode=${1:-}
case "$mode" in
  smoke) expected=1; concurrency=${2:-1}; limit=(--limit 1) ;;
  full) expected=4517; concurrency=${2:-2}; limit=() ;;
  *) echo "Usage: bash /home/chushi/mimodata/uni-agent-oracle/r2e-verified-oracle/run-oracle.sh smoke|full [CONCURRENCY]" >&2; exit 2 ;;
esac
[[ "$concurrency" =~ ^[1-9][0-9]*$ ]] || { echo "CONCURRENCY must be positive." >&2; exit 2; }

package_dir=/home/chushi/mimodata/uni-agent-oracle/r2e-verified-oracle
checkout=/home/chushi/uni-agent-r2e-57968542
venv=/home/chushi/r2e-oracle-venv
run_root=/tmp/r2e-oracle-verified
run_dir="$run_root/$mode"
parquet="$run_root/data/r2e_verified_dedup_uni_agent.parquet"

[[ -f "$parquet" ]] || { echo "Run $package_dir/prepare.sh first." >&2; exit 1; }
[[ -x "$venv/bin/python" && -d "$checkout/uni_agent" ]] || { echo "Run $package_dir/setup.sh first." >&2; exit 1; }
[[ ! -e "$run_dir/results.json" ]] || { echo "Results already exist: $run_dir/results.json" >&2; exit 1; }
if [[ "$mode" == full ]]; then
  "$venv/bin/python" -c \
    'import json; p="/tmp/r2e-oracle-verified/smoke/summary.json"; assert json.load(open(p))["all_passed"], "Smoke Oracle has not passed"'
fi

docker info --format 'Docker {{.ServerVersion}}, data root {{.DockerRootDir}}'
mkdir -p "$run_dir/tmp" "$run_dir/logs" "$run_root/huggingface"
export PYTHONPATH="$checkout"
export HF_HOME="$run_root/huggingface"
export TMPDIR="$run_dir/tmp"
export RAY_TMPDIR
RAY_TMPDIR=$(mktemp -d /tmp/uaray-r2e.XXXXXX)
export NUM_WORKERS="$concurrency"
unset RAY_ADDRESS

"$venv/bin/python" "$package_dir/parallel_infer_api.py" \
  --data-path "$parquet" \
  --task-config "$package_dir/oracle-docker.yaml" \
  --base-url http://unused.invalid/v1 \
  --concurrency "$concurrency" \
  --log-dir "$run_dir/logs" \
  --result-path "$run_dir/results.json" \
  "${limit[@]}" 2>&1 | tee "$run_dir/driver.log"

"$venv/bin/python" "$package_dir/summarize_results.py" \
  --results "$run_dir/results.json" \
  --output "$run_dir/summary.json" \
  --expected "$expected"
