#!/usr/bin/env bash
set -euo pipefail

package_dir=/home/chushi/mimodata/uni-agent-oracle/r2e-verified-oracle
checkout=/home/chushi/uni-agent-r2e-57968542
venv=/home/chushi/r2e-oracle-venv
revision=57968542cab253bb02db7c323b20431eb899c538

[[ -f "$package_dir/requirements.txt" ]] || { echo "Missing $package_dir; clone mimodata first." >&2; exit 1; }
if [[ ! -d "$checkout/.git" ]]; then
  git clone --filter=blob:none --single-branch --branch dsv4f_recipe \
    https://github.com/verl-project/uni-agent.git "$checkout"
  git -C "$checkout" checkout --detach "$revision"
fi
[[ "$(git -C "$checkout" rev-parse HEAD)" == "$revision" ]] || {
  echo "Uni-Agent checkout is not at $revision: $checkout" >&2
  exit 1
}

python3.12 -m venv "$venv"
"$venv/bin/python" -m pip install --upgrade pip
"$venv/bin/python" -m pip install -r "$package_dir/requirements.txt"
PYTHONPATH="$checkout" "$venv/bin/python" -c \
  'import ray, datasets; from uni_agent.tasks.r2e_gym.task import R2EGymTask; print("R2E Oracle imports OK")'
docker info --format 'Docker {{.ServerVersion}}, data root {{.DockerRootDir}}'
echo "Environment ready: $venv"
