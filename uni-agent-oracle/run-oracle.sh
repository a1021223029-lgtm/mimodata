#!/usr/bin/env bash
set -euo pipefail

if (( $# < 7 )); then
    echo 'Usage: bash run-oracle.sh UNI_AGENT_CHECKOUT RUN_DIR CONCURRENCY --manifest FILE --archive FILE [--archive FILE ...]' >&2
    echo '       bash run-oracle.sh UNI_AGENT_CHECKOUT RUN_DIR CONCURRENCY --manifest FILE --archives-dir DIR' >&2
    echo '       bash run-oracle.sh UNI_AGENT_CHECKOUT RUN_DIR CONCURRENCY --manifest FILE --tasks-dir DIR' >&2
    exit 2
fi

script_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)
checkout=$(realpath -e -- "$1")
run_dir=$(realpath -m -- "$2")
concurrency=$3
shift 3

if [[ ! "$concurrency" =~ ^[1-9][0-9]*$ ]]; then
    echo 'CONCURRENCY must be a positive integer.' >&2
    exit 2
fi

entrypoint="$script_dir/parallel_infer_api.py"
[[ -d "$checkout/uni_agent" ]] || { echo "Missing uni-agent package under $checkout" >&2; exit 2; }
home_dir=$(realpath -e -- "$HOME")
case "$run_dir/" in
    "$home_dir/"*) echo 'RUN_DIR must be outside the user home.' >&2; exit 2 ;;
esac

docker info --format 'Docker {{.ServerVersion}}, data root {{.DockerRootDir}}'
harbor --version
mkdir -- "$run_dir"
mkdir -- "$run_dir/tmp"

export TMPDIR="$run_dir/tmp"
export RAY_TMPDIR
# Ray uses Unix sockets with a fixed path-length limit.
RAY_TMPDIR=$(mktemp -d /tmp/uaray.XXXXXX)
export HF_HOME="$run_dir/huggingface"
export PYTHONPATH="$checkout${PYTHONPATH:+:$PYTHONPATH}"
export NUM_WORKERS="$concurrency"
unset RAY_ADDRESS

python "$script_dir/prepare_tasks.py" --run-dir "$run_dir" "$@"
exec python "$entrypoint" \
    --data-path "$run_dir/tasks.parquet" \
    --task-config "$script_dir/oracle-docker.yaml" \
    --base-url http://unused.invalid/v1 \
    --concurrency "$concurrency" \
    --log-dir "$run_dir/logs" \
    --result-path "$run_dir/results.json"
