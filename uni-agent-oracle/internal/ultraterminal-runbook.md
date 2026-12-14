# UltraTerminal Oracle 和 NOP

评测结果与任务清单见[全量结果快照](../ultraterminal/results.md)和[单独评测的任务结果](../ultraterminal/additional-validation/README.md)。

在 Linux 作业节点运行下面的命令。`mimodata` 的 `uni-agent` 子模块固定了运行版本。`harbor_preprocess.py` 按任务 ID 生成 uni-agent 需要的 Parquet，Oracle 和 NOP 都直接调用子模块里的 `examples/inference/parallel_infer_api.py`。[上游入口](https://github.com/verl-project/uni-agent/blob/57968542cab253bb02db7c323b20431eb899c538/examples/inference/parallel_infer_api.py)

同一份 Parquet 通过 `--task-config` 切换两轮。Oracle 执行参考解，预期分数是 `1.0`。NOP 从干净的环境直接进入评分，预期分数是 `0.0`。上游的 `parallel_run_oracle.py` 固定执行 Oracle 模式，本页用支持两轮配置切换的 `parallel_infer_api.py`。

示例使用已审阅的 Cedar 和 OpenFGA 授权策略任务。批量 ID 清单只纳入已审阅、具有完整 Harbor 任务包的任务。[UltraTerminal 数据卡](https://huggingface.co/datasets/harness-hub/UltraTerminal)

## 准备 E2B 环境

在现有作业的 Bash shell 中进入 `mimodata` 根目录。以下命令需要 Python 3.12。把 venv、索引和运行目录放到节点临时盘或 scratch。

```bash
umask 077

git submodule update --init -- uni-agent
tools_dir=$(realpath uni-agent-oracle)
checkout=$(realpath uni-agent)
entrypoint="$checkout/examples/inference/parallel_infer_api.py"
work=$(mktemp -d /tmp/uni-agent-e2b.XXXXXX)

python3.12 -m venv "$work/venv"
source "$work/venv/bin/activate"

python -m pip install \
  'harbor[e2b]==0.28.0' 'e2b==2.67.1' 'python-dateutil>=2.9,<3' \
  'ray==2.61.0' 'datasets==5.2.0' \
  hydra-core pyzmq pillow cachetools fastapi uvicorn pandas xxhash
python -m pip check

export PYTHONPATH="$checkout${PYTHONPATH:+:$PYTHONPATH}"
export HF_HOME="$work/hf"
export TMPDIR="$work/tmp"
mkdir -p "$TMPDIR"
unset RAY_ADDRESS

export NUM_WORKERS=1
export RAY_USAGE_STATS_ENABLED=0
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1
export RAY_num_server_call_thread=2 RAY_core_worker_num_server_call_thread=2
export RAY_num_grpc_internal_threads=2 RAY_worker_num_grpc_internal_threads=2
export RAY_gcs_server_rpc_client_thread_num=2 RAY_gcs_server_rpc_server_thread_num=2
export RAY_object_manager_rpc_threads_num=2
```

如果作业环境已经注入 `E2B_API_KEY`，直接复用。否则执行下面的命令，按提示粘贴密钥。输入不会回显。集群在 `e2b.dev` 域名下已验证可连接，以下配置会让 SDK 使用该域名。[E2B 的 Harbor 配置说明](https://e2b.dev/integrations/harbor) · [E2B SDK 域名配置](https://github.com/e2b-dev/e2b/blob/main/packages/python-sdk/README.md)

```bash
if [[ -z ${E2B_API_KEY:-} ]]; then
  IFS= read -r -s -p 'E2B API key: ' E2B_API_KEY
  printf '\n'
fi
test -n "$E2B_API_KEY"
export E2B_API_KEY
export E2B_DOMAIN=e2b.dev

harbor --version
python -c 'from harbor.environments.e2b import E2BEnvironment; E2BEnvironment.preflight()'
```

上面的预检检查本地环境和凭据是否已设置。下面的单条验证会实际连接 E2B、创建沙箱并检查评分。`--concurrency` 控制在途 trial 数，并行启动 Oracle 和 NOP 时要把两边的并发一起计入 E2B 账户额度。`--base-url` 是 CLI 的占位参数，两轮均无需模型服务或 GPU。

## 准备任务文件

已有任务目录时，把 `task_root` 设为包含各任务子目录的父目录。每个任务子目录包含 `task.toml`、`instruction.md`、环境定义、`solution/solve.sh` 和 `tests/test.sh`。

```bash
task_root=$(realpath /path/to/reviewed-harbor-tasks)
```

要用本页的 Cedar 示例，可以在同一个 shell 下载并校验公开授权策略归档，再设置任务目录。

```bash
mkdir -p "$work/staged"
revision=bcf9795872190c41f407e20f54dbb053e0b2c298

curl -fsSL \
  "https://huggingface.co/datasets/harness-hub/UltraTerminal/resolve/$revision/bundles/cyber-authorization.tar.gz" \
  -o "$work/authorization.tar.gz" &&
printf '%s  %s\n' \
  6720c802b48f5c15b9952370f527408c4672cfd0ea5e50c16833f59e4d317cbd \
  "$work/authorization.tar.gz" | sha256sum -c - &&
python -m tarfile --filter data -e "$work/authorization.tar.gz" "$work/staged" &&
task_root="$work/staged/tasks"
```

JSONL 只有任务索引时，先用 `task_repo`、`task_revision` 和 `task_path` 获取实际任务包。压缩包和已有 Parquet 的通用用法见[其他输入格式](../README.md#输入格式)。[UltraTerminal 任务文件说明](https://huggingface.co/datasets/harness-hub/UltraTerminal#download-task-files)

## 单条验证

下面用一个 Cedar 任务生成一行 Parquet，随后各运行一次 Oracle 和 NOP。换任务时，把 `task_id` 改成已审阅的任务目录名。

```bash
task_id=cedar_authorization-0062a76719bc2b2148d7
run=$(mktemp -d "$work/single.XXXXXX")
mkdir -p "$run/oracle" "$run/nop"

python "$tools_dir/tools/harbor_preprocess.py" \
  --task-root "$task_root/$task_id" \
  --local-save-dir "$run/index"

parquet="$run/index/harbor_$task_id.parquet"
test -s "$parquet"

RAY_TMPDIR="$(mktemp -d /tmp/uaray.XXXXXX)" \
python "$entrypoint" \
  --data-path "$parquet" \
  --task-config "$tools_dir/configs/oracle-e2b.yaml" \
  --base-url http://unused.invalid/v1 \
  --concurrency 1 \
  --log-dir "$run/oracle/logs" \
  --result-path "$run/oracle/results.json"

RAY_TMPDIR="$(mktemp -d /tmp/uaray.XXXXXX)" \
python "$entrypoint" \
  --data-path "$parquet" \
  --task-config "$tools_dir/configs/nop-e2b.yaml" \
  --base-url http://unused.invalid/v1 \
  --concurrency 1 \
  --log-dir "$run/nop/logs" \
  --result-path "$run/nop/results.json"
```

执行[汇总结果](#汇总结果)中的命令。单条验证正常时，两次 `eval_completed` 都为 `true`，Oracle 的 reward 为 `1.0`，NOP 的 reward 为 `0.0`。

## 按 task ID 筛选后批量跑

在 `task-ids.txt` 里每行写一个已审阅的完整任务 ID。预处理会停在缺失 ID 或遇到同名目录时，避免把少跑的批次当作完整结果。Oracle 跑完后用同一份 Parquet 运行 NOP。

```bash
ids_file=$(realpath /path/to/reviewed-task-ids.txt)
test -s "$ids_file"
task_root=$(realpath "$task_root")
run=$(mktemp -d "$work/batch.XXXXXX")
mkdir -p "$run/oracle" "$run/nop"

python "$tools_dir/tools/harbor_preprocess.py" \
  --task-root "$task_root" \
  --task-ids-file "$ids_file" \
  --local-save-dir "$run/index"

parquet="$run/index/harbor_$(basename "$task_root").parquet"
test -s "$parquet"
concurrency=4

RAY_TMPDIR="$(mktemp -d /tmp/uaray.XXXXXX)" \
python "$entrypoint" \
  --data-path "$parquet" \
  --task-config "$tools_dir/configs/oracle-e2b.yaml" \
  --base-url http://unused.invalid/v1 \
  --concurrency "$concurrency" \
  --log-dir "$run/oracle/logs" \
  --result-path "$run/oracle/results.json"

RAY_TMPDIR="$(mktemp -d /tmp/uaray.XXXXXX)" \
python "$entrypoint" \
  --data-path "$parquet" \
  --task-config "$tools_dir/configs/nop-e2b.yaml" \
  --base-url http://unused.invalid/v1 \
  --concurrency "$concurrency" \
  --log-dir "$run/nop/logs" \
  --result-path "$run/nop/results.json"
```

已有 uni-agent 格式的 Parquet 时，可以直接从两条推理命令开始，先把 `parquet` 设为该文件的绝对路径，并创建新的 `$run/oracle` 和 `$run/nop` 目录。Parquet 中记录的绝对任务路径要在当前节点可读。

### 用 JSONL 的 pool 生成 Parquet

如果你的清单是 UltraTerminal JSONL，下面这段可以替换批量流程中的预处理。示例用完整的公开授权策略包和同版本索引。准备好 Parquet 后，执行上面的两条推理命令。

```bash
index="$work/tasks.jsonl"
curl -fsSL \
  "https://huggingface.co/datasets/harness-hub/UltraTerminal/resolve/$revision/data/tasks.jsonl" \
  -o "$index"

python "$tools_dir/tools/harbor_preprocess.py" \
  --task-root "$task_root" \
  --task-index "$index" \
  --pool cyber_authorization \
  --local-save-dir "$run/index"
```

## 汇总结果

在刚才的 `$run` 下生成 `pair-results.tsv`，按 `instance_id` 将 Oracle 和 NOP 对齐。下面需要 `jq`。即使某一轮没有返回完整 JSON，也会按 Parquet 里的预期任务保留逐任务行。

```bash
python - "$parquet" > "$run/instance-ids.txt" <<'PY'
import sys

import pyarrow.parquet as pq

for row in pq.read_table(sys.argv[1], columns=["extra_info"]).to_pylist():
    print(row["extra_info"]["tools_kwargs"]["task"]["metadata"]["instance_id"])
PY

for agent in oracle nop; do
  if ! jq -e '.results | type == "array"' "$run/$agent/results.json" >/dev/null 2>&1; then
    printf '{"results":[]}\n' > "$run/$agent/report-input.json"
  else
    cp "$run/$agent/results.json" "$run/$agent/report-input.json"
  fi
done

jq -nr \
  --rawfile ids "$run/instance-ids.txt" \
  --slurpfile oracle "$run/oracle/report-input.json" \
  --slurpfile nop "$run/nop/report-input.json" '
  def grade($trial; $expected):
    if $trial.eval_completed != true or ($trial.reward | type) != "number"
    then ["execution_error", null]
    elif $trial.reward == $expected
    then ["passed", $trial.reward]
    else ["failed", $trial.reward]
    end;
  ($oracle[0].results | INDEX(.instance_id)) as $o
  | ($nop[0].results | INDEX(.instance_id)) as $n
  | (["instance_id", "oracle_outcome", "oracle_reward", "nop_outcome", "nop_reward"],
     ($ids | split("\n")[] | select(length > 0) as $id
      | [$id] + grade($o[$id]; 1) + grade($n[$id]; 0)))
  | @tsv
' > "$run/pair-results.tsv"

printf '结果文件 %s\n' "$run/pair-results.tsv"
```

`passed` 表示有效分数符合该轮预期，`failed` 表示有效分数偏离预期，`execution_error` 表示该轮缺少有效分数。保留两个 `results.json` 和 `logs/`，便于定位镜像、网络、启动或评分问题。

## 使用 Docker

在同一套环境中，把两条命令的 `--task-config` 分别改成 `"$tools_dir/configs/oracle-docker.yaml"` 和 `"$tools_dir/configs/nop-docker.yaml"`。先确认下面两条命令正常。Docker 的数据目录和被挂载的任务目录都应在用户 home 之外。

```bash
docker info --format '{{.ServerVersion}} {{.DockerRootDir}}'
docker compose version
```


环境构建与评分的技术记录见[技术说明](technical-notes.md)。
