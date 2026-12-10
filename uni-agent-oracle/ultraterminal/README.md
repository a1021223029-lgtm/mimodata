# UltraTerminal Oracle 和 NOP

命令使用 uni-agent `dsv4f_recipe` 提交 `57968542cab253bb02db7c323b20431eb899c538` 的两个原样副本。[`harbor_preprocess.py`](../harbor_preprocess.py) 从本地 Harbor 目录生成 Parquet。[`parallel_infer_api.py`](../parallel_infer_api.py) 读取 Parquet，再调用 Harbor 执行 Oracle 或 NOP。[许可证](../LICENSE.uni-agent)

本页的批量示例覆盖 UltraTerminal `cyber_authorization` 池的全部 **1,000 条 Cedar 和 OpenFGA 策略审计任务**。UltraTerminal 全集有 4,923 条，其中 `hard` 含漏洞复现任务，`dev_panel_100` 省略了参考解。以下命令使用公开的纯授权策略归档。[UltraTerminal 数据卡](https://huggingface.co/datasets/harness-hub/UltraTerminal)

## 先准备环境和任务目录

在 Linux 作业节点的 `mimodata` 根目录运行。按[环境准备](../README.md#准备环境)激活 venv，保留 `$work/uni-agent` checkout。可用同一套 Python 环境跑两种 agent。`jq` 仅用于汇总报告。

```bash
docker info --format '{{.ServerVersion}} {{.DockerRootDir}}'
docker compose version

tools_dir=$(realpath uni-agent-oracle)
checkout=$(realpath "$work/uni-agent")
run=$(mktemp -d /tmp/ultraterminal-auth.XXXXXX)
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
export PYTHONPATH="$checkout${PYTHONPATH:+:$PYTHONPATH}"
```

摘要固定所使用的公开归档版本。任务目录、日志和 Docker 挂载源放在节点的 `/tmp` 或 scratch，避免挂载 `/home/chushi`。如果已经有一批已审阅的本地 Harbor 任务，把 `task_root` 换成它们的父目录即可。预处理器递归查找 `task.toml`，用任务目录的绝对路径写出 Parquet，不需要 manifest。索引建好后应保留任务目录。

在 Bash 中定义下面的函数。两个步骤都使用同一个上游推理脚本，区别只有 agent 配置和输出目录。`--base-url` 是入口要求的占位参数。Oracle 和 NOP 不需要模型服务。

```bash
eval_agent() (
  set -e
  local agent="$1" parquet="$2" output="$3" concurrency="$4"
  mkdir -p "$output/tmp"
  unset RAY_ADDRESS
  export NUM_WORKERS="${NUM_WORKERS:-4}"
  export TMPDIR="$output/tmp" HF_HOME="$run/hf"
  export RAY_TMPDIR="$(mktemp -d /tmp/uaray.XXXXXX)"
  export CUDA_VISIBLE_DEVICES='' HIP_VISIBLE_DEVICES='' ROCR_VISIBLE_DEVICES=''
  python "$tools_dir/parallel_infer_api.py" \
    --data-path "$parquet" \
    --task-config "$tools_dir/$agent-docker.yaml" \
    --base-url http://unused.invalid/v1 \
    --concurrency "$concurrency" \
    --log-dir "$output/logs" \
    --result-path "$output/results.json"
)
```

## 单条验证

用 `--task-root` 指定某一个任务目录，生成只含一行的 Parquet。下面两条推理命令会分别创建独立的 Docker trial。

```bash
task_id=cedar_authorization-0062a76719bc2b2148d7
python "$tools_dir/harbor_preprocess.py" \
  --task-root "$task_root/$task_id" \
  --local-save-dir "$run/single-index"
parquet="$run/single-index/harbor_$task_id.parquet"

eval_agent oracle "$parquet" "$run/single-oracle" 1
eval_agent nop "$parquet" "$run/single-nop" 1
```

在各自的 `results.json` 中，两次 trial 都应有 `eval_completed: true`。Oracle 预期 `reward: 1.0`，NOP 预期 `reward: 0.0`。NOP 的 `resolved: false` 是空白提交被 verifier 拒绝的正常结果。

## 批量运行

把 `--task-root` 指向整个已选批次的父目录。预处理只跑一次，两轮复用同一份 Parquet。下面并行启动两轮，各 24 个 in-flight trial，共最多 48 个。根据节点的 Docker 启动能力调整并发。高并发下若出现网络隔离能力探测超时，降低并发再跑。`NUM_WORKERS=8` 是每轮的 Ray worker 上限。

```bash
python "$tools_dir/harbor_preprocess.py" \
  --task-root "$task_root" \
  --local-save-dir "$run/index"
parquet=$(find "$run/index" -maxdepth 1 -name 'harbor_*.parquet' -print -quit)
test -n "$parquet"

mkdir -p "$run/oracle" "$run/nop"
export NUM_WORKERS=8
eval_agent oracle "$parquet" "$run/oracle" 24 >"$run/oracle/driver.log" 2>&1 &
oracle_pid=$!
sleep 3
eval_agent nop "$parquet" "$run/nop" 24 >"$run/nop/driver.log" 2>&1 &
nop_pid=$!
wait "$oracle_pid"; oracle_status=$?
wait "$nop_pid"; nop_status=$?
printf 'Oracle driver exit: %s\nNOP driver exit: %s\n' "$oracle_status" "$nop_status"
```

复用其他数据集时，输入可以是一个 Harbor 任务目录、一批已审阅的任务目录，或已经生成且路径仍有效的 uni-agent Parquet。后一种情况从 `eval_agent` 开始即可。每次使用新的输出目录，让两轮 trial 日志和结果独立保存。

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

同时核对两份 `results.json` 的 `summary.total_rollouts` 是否都等于 Parquet 行数。`driver.log` 可用来定位驱动错误，各 trial 的日志在对应的 `logs/` 目录。`unexpected_reward` 表示 verifier 执行成功但分数不符合该轮预期。
