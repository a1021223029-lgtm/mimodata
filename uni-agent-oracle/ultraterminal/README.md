# UltraTerminal Oracle 和 NOP

全量评测快照、3,135 个双通过 task 和其余 1,788 个 task 的状态清单见[评测汇总](418182-results.md)。

作业 409493 的批次异常、根因和补跑状态见[故障记录](409493-incident-log.md)。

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

### 同一任务包在 Docker 和 E2B 上的结果

在作业 `401926` 上，用同一数据集版本、校验值一致的原始任务包，在 Docker 和 E2B 上分别跑 Oracle 和 NOP。两个后端都使用 Harbor `0.28.0`，并采用默认镜像构建配置。Docker 的任务与运行目录在 `/tmp`，Harbor 的默认 trial 目录由 uni-agent `uni_agent/tasks/harbor/task.py` 中的 `_TEMP_TRIALS_DIR` 设为 `/tmp/harbor-trials`。

| Task ID | Docker Oracle | Docker NOP | E2B Oracle | E2B NOP |
| --- | --- | --- | --- | --- |
| `task_00137_41c355` | `1.0`，15 项测试通过 | `0.0`，有效评分 | 原始分数 `0.0`，缺少 `/backups/` | 原始分数 `0.0`，同样缺少 `/backups/` |
| `task_00364_d9c817` | `1.0`，17 项测试通过 | `0.0`，有效评分 | 原始分数 `0.0`，缺少 `/app/testdata/empty.bin` | `0.0`，评分完成 |

这两条任务的 Dockerfile 都会执行 `setup.sh` 来准备目录或输入文件。Docker 上两条都双通过。E2B 上复现了初始化产物缺失，评分脚本仍然生成 `0.0`。验收时把有明确缺素材证据的评分记为执行错误，并保留原始分数。这个对照只覆盖上述两条任务。同一任务的最终验收应使用同一后端和环境配置下的 Oracle 与 NOP 结果。

## E2B 跳过任务 Dockerfile 的复现和修复

### 现象和原因

部分任务的 `task.toml` 将 `[environment].docker_image` 指向共享基础镜像，任务自己的数据和目录由 `environment/Dockerfile` 准备。Harbor 默认用声明的镜像构建 E2B 模板，此时跳过任务 Dockerfile 里的 `COPY`、`WORKDIR` 和初始化步骤。例如输入没有被复制到 `/home/user/input` 时，健康检查会超时。`/workspace` 缺失时，E2B 会报 `cwd '/workspace' does not exist`。

### 应用补丁

在[准备 E2B 环境](#准备-e2b-环境)用的同一个 Bash shell 执行。补丁适用于仓库固定的 uni-agent 子模块提交。首次对该 checkout 应用时执行这两行。

```bash
git -C "$checkout" apply --check "$tools_dir/patches/harbor-force-build.patch"
git -C "$checkout" apply "$tools_dir/patches/harbor-force-build.patch"
```

[补丁](../patches/harbor-force-build.patch)在 Harbor 任务配置里新增 `harbor_force_build`，默认 `false`。设为 `true` 时，uni-agent 在调用 `harbor trial start` 时加入 `--force-build`，使 Harbor 使用任务的 Dockerfile 构建 E2B 模板。批量运行时，把这个字段写进需要构建的那一批的 Oracle 和 NOP YAML，两轮继续调用原来的 `parallel_infer_api.py`。

```yaml
- name: harbor
  agent:
    name: oracle
  harbor_env: e2b
  harbor_force_build: true
  add_model_host_to_allowlist: false
```

### 用一个最小任务验证

这个示例使用公开的 Python 基础镜像。唯一的输入文件必须经过 Dockerfile 的 `COPY` 才会出现在 Oracle 参考解读取的位置。命令会比较三次试跑，保留各自的日志和结果。

```bash
repro=$(mktemp -d "$work/force-build-repro.XXXXXX")
fixture="$repro/harbor-force-build-demo"
mkdir -p "$fixture/environment" "$fixture/solution" "$fixture/tests"

cat > "$fixture/task.toml" <<'TASK'
version = "1.0"

[agent]
timeout_sec = 45

[verifier]
timeout_sec = 30

[environment]
docker_image = "python:3.12-slim"
cpus = 1
memory_mb = 1024
storage_mb = 4096
TASK
printf '%s\n' 'Copy the fixture into /tmp/harbor-force-build-demo.answer.' > "$fixture/instruction.md"
printf '%s\n' 'force-build-ok' > "$fixture/environment/fixture.txt"

cat > "$fixture/environment/Dockerfile" <<'DOCKERFILE'
FROM python:3.12-slim
WORKDIR /
COPY fixture.txt /opt/harbor-force-build-demo/fixture.txt
DOCKERFILE

cat > "$fixture/solution/solve.sh" <<'SOLUTION'
#!/bin/bash
set -eu
cp /opt/harbor-force-build-demo/fixture.txt /tmp/harbor-force-build-demo.answer
SOLUTION

cat > "$fixture/tests/test.sh" <<'VERIFIER'
#!/bin/bash
set -eu
mkdir -p /logs/verifier
if grep -qx force-build-ok /tmp/harbor-force-build-demo.answer 2>/dev/null; then
  printf '1\n' > /logs/verifier/reward.txt
else
  printf '0\n' > /logs/verifier/reward.txt
fi
VERIFIER

chmod +x "$fixture/solution/solve.sh" "$fixture/tests/test.sh"

python "$tools_dir/tools/harbor_preprocess.py" \
  --task-root "$fixture" \
  --local-save-dir "$repro/index"
parquet="$repro/index/harbor_harbor-force-build-demo.parquet"

cp "$tools_dir/configs/oracle-e2b.yaml" "$repro/oracle-default.yaml"
cp "$tools_dir/configs/oracle-e2b.yaml" "$repro/oracle-force.yaml"
cp "$tools_dir/configs/nop-e2b.yaml" "$repro/nop-force.yaml"
printf '  harbor_force_build: true\n' >> "$repro/oracle-force.yaml"
printf '  harbor_force_build: true\n' >> "$repro/nop-force.yaml"

for trial in oracle-default oracle-force nop-force; do
  mkdir -p "$repro/$trial"
  RAY_TMPDIR="$(mktemp -d /tmp/uaray.XXXXXX)" \
  python "$entrypoint" \
    --data-path "$parquet" \
    --task-config "$repro/$trial.yaml" \
    --base-url http://unused.invalid/v1 \
    --concurrency 1 \
    --log-dir "$repro/$trial/logs" \
    --result-path "$repro/$trial/results.json"

  jq -r --arg trial "$trial" \
    '.results[] | [$trial, .eval_completed, .reward] | @tsv' \
    "$repro/$trial/results.json"
done
```

对照 `eval_completed` 和 `reward`。用 Harbor 0.28.0 和 E2B 验证时，默认 Oracle 因找不到输入文件而返回 `eval_completed=false`。强制构建后，Oracle 返回 `true / 1.0`，NOP 返回 `true / 0.0`。缺少输入文件的具体报错位于默认 Oracle 的 `logs/`。

## UltraTerminal 任务缺少 pytest

### 原因、责任和修复

这次故障在作业 401926 上使用 uni-agent、Harbor 0.28.0 和 E2B 时发现。受影响任务的 `tests/test.sh` 通过 `python3 -I -m pytest` 运行评分，但任务环境没有为这个 Python 安装 `pytest`。例如 `cli-csv-schema-etl` 的 Dockerfile 会准备工作目录和输入文件，却没有安装 `pytest`。评分日志报 `/usr/local/bin/python3: No module named pytest`。评分脚本仍写出 `0.0` 并正常退出，所以原始 Oracle 输出看起来像参考解未通过。这个分数应归为**执行错误**。

| 问题 | 修复责任 | 修复方法 |
| --- | --- | --- |
| 任务环境缺少评分依赖 | UltraTerminal 任务包维护者 | 在任务的 `environment/Dockerfile` 中安装并验证 `pytest`。如果发布预构建镜像，也要重建镜像并更新 `task.toml` 中的引用。 |
| 评分脚本把依赖缺失记为零分 | UltraTerminal 评分脚本维护者 | 在写入默认分数前检查评分依赖。检查失败时让 verifier 报执行错误并且不写 reward。评分真正执行并判定任务未完成时才写 `0.0`。 |
| Harbor 选用的 E2B 模板未包含任务 Dockerfile 的修改 | 使用预构建镜像的运行配置 | 让 Harbor 使用更新后的镜像，或按[上一节](#e2b-跳过任务-dockerfile-的复现和修复)应用补丁，并在 Oracle 和 NOP 的任务 YAML 中开启 `harbor_force_build: true`。 |

已验证的依赖修复是在受影响任务的 Dockerfile 构建阶段加入以下命令。安装和验证使用评分脚本调用的同一个 Python。

```dockerfile
RUN python3 -m pip install --no-cache-dir pytest==8.4.2 \
    && python3 -I -m pytest --version
```

这批复跑使用作业节点上的任务副本，任务包的上游版本仍以数据集发布内容为准。评分脚本的错误处理是给上游的修复建议。当前汇总根据原始评分日志，将确认缺少 `pytest` 的旧结果标成执行错误，再用有效复跑结果更新任务状态。

### 受影响任务和复跑结果

截至 2026-12-10 16:35（北京时间），已从本次 Oracle 评分日志确认 30 条任务出现此故障，均属于 `frontier_synth`。这 30 条原始 Oracle 都记录为 `0.0`，补齐依赖后均复跑通过，得分 `1.0`。其中 `cli-csv-schema-etl` 的 9 个 pytest 测试全部通过。截至这个快照，这 30 条在本次汇总中尚无 NOP 出分记录。

| Task ID | 原始 Oracle | 修复后 Oracle | NOP |
| --- | --- | --- | --- |
| `build-cache-cas` | `0.0`（评分未启动） | `1.0`（通过） | 尚未出分 |
| `cas-patch-store` | `0.0`（评分未启动） | `1.0`（通过） | 尚未出分 |
| `cli-btree-index-tool` | `0.0`（评分未启动） | `1.0`（通过） | 尚未出分 |
| `cli-circuit-breaker-sim` | `0.0`（评分未启动） | `1.0`（通过） | 尚未出分 |
| `cli-crdt-state-merge` | `0.0`（评分未启动） | `1.0`（通过） | 尚未出分 |
| `cli-csv-schema-etl` | `0.0`（评分未启动） | `1.0`（通过） | 尚未出分 |
| `cli-dns-zone-compiler` | `0.0`（评分未启动） | `1.0`（通过） | 尚未出分 |
| `cli-event-rule-router` | `0.0`（评分未启动） | `1.0`（通过） | 尚未出分 |
| `cli-feature-matrix-eval` | `0.0`（评分未启动） | `1.0`（通过） | 尚未出分 |
| `cli-invoice-tax-engine` | `0.0`（评分未启动） | `1.0`（通过） | 尚未出分 |
| `cli-ledger-reconciler` | `0.0`（评分未启动） | `1.0`（通过） | 尚未出分 |
| `cli-log-query-dsl` | `0.0`（评分未启动） | `1.0`（通过） | 尚未出分 |
| `cli-makefile-task-exec` | `0.0`（评分未启动） | `1.0`（通过） | 尚未出分 |
| `cli-mvcc-kv-snapshot` | `0.0`（评分未启动） | `1.0`（通过） | 尚未出分 |
| `cli-pii-redact-policy` | `0.0`（评分未启动） | `1.0`（通过） | 尚未出分 |
| `cli-raft-log-sim` | `0.0`（评分未启动） | `1.0`（通过） | 尚未出分 |
| `cli-shipment-route-plan` | `0.0`（评分未启动） | `1.0`（通过） | 尚未出分 |
| `cli-sql-query-planner` | `0.0`（评分未启动） | `1.0`（通过） | 尚未出分 |
| `cli-tar-manifest-pack` | `0.0`（评分未启动） | `1.0`（通过） | 尚未出分 |
| `cli-toml-env-overlay` | `0.0`（评分未启动） | `1.0`（通过） | 尚未出分 |
| `cli-unified-diff-patch` | `0.0`（评分未启动） | `1.0`（通过） | 尚未出分 |
| `cli-wheel-dep-solver` | `0.0`（评分未启动） | `1.0`（通过） | 尚未出分 |
| `cli-workflow-dag-state` | `0.0`（评分未启动） | `1.0`（通过） | 尚未出分 |
| `cron-dep-scheduler` | `0.0`（评分未启动） | `1.0`（通过） | 尚未出分 |
| `dag-tx-runner` | `0.0`（评分未启动） | `1.0`（通过） | 尚未出分 |
| `etl-lineage-catalog` | `0.0`（评分未启动） | `1.0`（通过） | 尚未出分 |
| `ledger-quota-enforcer` | `0.0`（评分未启动） | `1.0`（通过） | 尚未出分 |
| `media-audio-biquad-dsp` | `0.0`（评分未启动） | `1.0`（通过） | 尚未出分 |
| `media-color-palette-wcag` | `0.0`（评分未启动） | `1.0`（通过） | 尚未出分 |
| `media-color-palette-wcag-evolved-v2` | `0.0`（评分未启动） | `1.0`（通过） | 尚未出分 |
