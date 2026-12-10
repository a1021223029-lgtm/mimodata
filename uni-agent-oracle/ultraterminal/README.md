# UltraTerminal Oracle 和 NOP

命令基于 uni-agent `dsv4f_recipe` 提交 `57968542cab253bb02db7c323b20431eb899c538`。[`harbor_preprocess.py`](../harbor_preprocess.py) 在上游预处理器上加了按 pool 或任务 ID 筛选的参数。[`parallel_infer_api.py`](../parallel_infer_api.py) 保持上游原样，负责读取 Parquet 并调用 Harbor 执行 Oracle 或 NOP。[许可证](../LICENSE.uni-agent)

本页的批量示例覆盖 UltraTerminal `cyber_authorization` 池的全部 **1,000 条 Cedar 和 OpenFGA 策略审计任务**。UltraTerminal 全集有 4,923 条，其中 `hard` 含漏洞复现任务，`dev_panel_100` 省略了参考解。以下命令使用公开的纯授权策略归档。[UltraTerminal 数据卡](https://huggingface.co/datasets/harness-hub/UltraTerminal)

## 先准备环境

在 Linux 作业节点的 `mimodata` 根目录运行。按[环境准备](../README.md#准备环境)激活 venv，保留 `$work/uni-agent` checkout。可用同一套 Python 环境跑两种 agent。`jq` 仅用于汇总报告。

```bash
docker info --format '{{.ServerVersion}} {{.DockerRootDir}}'
docker compose version

tools_dir=$(realpath uni-agent-oracle)
checkout=$(realpath "$work/uni-agent")
run=$(mktemp -d /tmp/ultraterminal-auth.XXXXXX)
export PYTHONPATH="$checkout${PYTHONPATH:+:$PYTHONPATH}"
export HF_HOME="$run/hf"
export RAY_TMPDIR="$(mktemp -d /tmp/uaray.XXXXXX)"
export TMPDIR="$run/tmp"
mkdir -p "$TMPDIR"
unset RAY_ADDRESS
```

## 按输入格式准备任务目录

### 输入是压缩包

下面下载 UltraTerminal 的公开授权策略归档，检查摘要后解包。手里已经有其他经审阅的 Harbor 归档时，直接用该归档路径替换解包命令中的 `$run/authorization.tar.gz`，然后将 `task_root` 设为解包后包含任务的父目录。

```bash
mkdir -p "$run/staged"
curl -fsSL \
  https://huggingface.co/datasets/harness-hub/UltraTerminal/resolve/main/bundles/cyber-authorization.tar.gz \
  -o "$run/authorization.tar.gz"
printf '%s  %s\n' \
  6720c802b48f5c15b9952370f527408c4672cfd0ea5e50c16833f59e4d317cbd \
  "$run/authorization.tar.gz" | sha256sum -c - &&
python -c 'import sys,tarfile; tarfile.open(sys.argv[1], "r:gz").extractall(sys.argv[2], filter="data")' \
  "$run/authorization.tar.gz" "$run/staged"

task_root="$run/staged/tasks"
```

### 输入是 JSONL

UltraTerminal 的 JSONL 是任务索引。`--task-index` 指向 JSONL，`--pool` 选择其中的 pool，`--task-root` 指向已经解包的任务目录。预处理脚本按导入的 ID 筛选目录，在原位置为匹配的任务建索引。只拿到 JSONL 时，要先根据索引里的 `task_repo`、`task_revision` 和 `task_path` 获取任务文件。 [索引字段和任务文件说明](https://huggingface.co/datasets/harness-hub/UltraTerminal#download-task-files)

```bash
index="$run/tasks.jsonl"
curl -fsSL \
  https://huggingface.co/datasets/harness-hub/UltraTerminal/resolve/main/data/tasks.jsonl \
  -o "$index"

pool=cyber_authorization
python "$tools_dir/harbor_preprocess.py" \
  --task-root "$task_root" \
  --task-index "$index" \
  --pool "$pool" \
  --local-save-dir "$run/index/$pool"
```

分多个 pool 跑时，换 `pool` 的值和输出目录，每次用该次生成的 Parquet 跑 Oracle 和 NOP。如果索引选中的任务在本地缺包，脚本会报出缺失的数量和部分 ID，避免把缺了任务的一批当成完整 pool。

### 按任务 ID 点选

如果只想选 pool 中的一部分，写一份 `task-ids.txt`，每行一个任务目录名。用 `--task-ids-file` 代替 `--task-index` 和 `--pool`。

```bash
python "$tools_dir/harbor_preprocess.py" \
  --task-root "$task_root" \
  --task-ids-file "$run/task-ids.txt" \
  --local-save-dir "$run/index/selected"
```

### 输入已经是 Harbor 任务目录

直接把 `task_root` 设为本地已审阅的任务目录或其父目录。以上三种输入最后都走同一个 `harbor_preprocess.py`，递归查找 `task.toml`，用绝对 `task_path` 写出 Parquet。索引建好后应保留任务目录。任务目录、日志和 Docker 挂载源都放在 `/tmp` 或节点 scratch，避免挂载 `/home/chushi`。

Oracle 和 NOP 都不需要模型服务。下面命令里的 `--base-url` 是上游入口要求的占位参数。

## 单条验证

用 `--task-root` 指定某一个任务目录，生成只含一行的 Parquet。下面两条推理命令会分别创建独立的 Docker trial。

```bash
task_id=cedar_authorization-0062a76719bc2b2148d7
python "$tools_dir/harbor_preprocess.py" \
  --task-root "$task_root/$task_id" \
  --local-save-dir "$run/single-index"
```

用同一个 Parquet 各跑一次。输出目录的名字分别是 `single-oracle` 和 `single-nop`。

```bash
parquet="$run/single-index/harbor_$task_id.parquet"

for agent in oracle nop; do
  mkdir -p "$run/single-$agent"
  python "$tools_dir/parallel_infer_api.py" \
    --data-path "$parquet" \
    --task-config "$tools_dir/$agent-docker.yaml" \
    --base-url http://unused.invalid/v1 \
    --concurrency 1 \
    --log-dir "$run/single-$agent/logs" \
    --result-path "$run/single-$agent/results.json"
done
```

在各自的 `results.json` 中，两次 trial 都应有 `eval_completed: true`。Oracle 预期 `reward: 1.0`，NOP 预期 `reward: 0.0`。NOP 的 `resolved: false` 是空白提交被 verifier 拒绝的正常结果。

## 批量运行

### 1. 生成整批 Parquet

把 `--task-root` 指向整个批次的父目录。上面的归档解出来的父目录名是 `tasks`，所以输出叫 `harbor_tasks.parquet`。用其他目录时，以预处理命令最后打印的输出路径为准。

```bash
python "$tools_dir/harbor_preprocess.py" \
  --task-root "$task_root" \
  --local-save-dir "$run/index"
```

### 2. 跑 Oracle

每轮内部可以并发。本例最多同时跑 24 道题，完成后保存结果再启动下一轮。

```bash
parquet="$run/index/harbor_tasks.parquet"
export NUM_WORKERS=8

mkdir -p "$run/oracle"
python "$tools_dir/parallel_infer_api.py" \
  --data-path "$parquet" \
  --task-config "$tools_dir/oracle-docker.yaml" \
  --base-url http://unused.invalid/v1 \
  --concurrency 24 \
  --log-dir "$run/oracle/logs" \
  --result-path "$run/oracle/results.json"
```

### 3. 跑 NOP

复用同一份 Parquet，把配置换成 `nop-docker.yaml`，输出到 `nop/`。Harbor 会为 NOP 创建独立的 trial。

```bash
mkdir -p "$run/nop"
python "$tools_dir/parallel_infer_api.py" \
  --data-path "$parquet" \
  --task-config "$tools_dir/nop-docker.yaml" \
  --base-url http://unused.invalid/v1 \
  --concurrency 24 \
  --log-dir "$run/nop/logs" \
  --result-path "$run/nop/results.json"
```

复用其他数据集时，更换第 1 步的任务目录。已有可用的 uni-agent Parquet 时，从第 2 步开始，把 `parquet` 指向你的文件。高并发下出现 Docker 探测超时，可以降低 `--concurrency`，用新的输出目录重跑受影响的 trial。

### 汇总结果

两轮结束后按 `instance_id` 对照。以下命令将 Oracle 与 NOP 的结果合并成一行一题的 TSV。只有两次都正常完成且 reward 分别等于 `1`、`0`，才记为 `passed`。

```bash
jq -sr '
  (.[0].results | INDEX(.instance_id)) as $oracle
  | (.[1].results | INDEX(.instance_id)) as $nop
  | (["instance_id", "oracle_reward", "nop_reward", "pair_status"],
     (($oracle + $nop) | keys[] as $id
      | $oracle[$id] as $o | $nop[$id] as $n
      | [$id, $o.reward, $n.reward,
         (if ($o.eval_completed != true or $n.eval_completed != true) then "execution_error"
          elif ($o.reward == 1 and $n.reward == 0) then "passed"
          else "unexpected_reward" end)]))
  | @tsv
' "$run/oracle/results.json" "$run/nop/results.json" > "$run/pair-results.tsv"
```

同时核对两份 `results.json` 的 `summary.total_rollouts` 是否都等于 Parquet 行数。运行进度显示在终端，各 trial 的日志在对应的 `logs/` 目录。`unexpected_reward` 表示 verifier 执行成功但分数不符合该轮预期。
