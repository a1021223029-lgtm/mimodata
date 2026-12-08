# MiMo-Harbor 验证记录

## Cyber 样例的数据与结果核查

本次 Cyber 下载缓存中的 1,000 个 task.toml 元数据都记录了同一个数据集 revision：ec955722d3c104e2a5b87dc49c75cebc23e8737d。该 revision 用作本目录匿名快照的数据来源记录。

本次静态核查读取了 Cyber 子集的 1,000 条任务索引，1,000 条通过目录结构和索引检查。Parquet 的行数也核对为 1,000。这里的「静态通过」表示数据可读取和索引，运行阶段的 reward 单独统计。

批次只统计指定启动时间之后、指定截止时间之前记录已结束的 Claude Code trial。未完成、超时、其他错误、判错和通过分开计数。执行超时指单个 trial 的 agent 执行阶段达到上限。

- 通过率分母是截止时已结束且已记录的 trial。对本次二元 reward，正分为通过，0 分为判错。
- 平均 reward 分母是有有效数值判分且执行无异常的 trial。
- 批次累计耗时是批次启动至快照截止的时间。归档中的逐条耗时是各 trial 单独计时。

[snapshots](snapshots/) 中的 `summary-*.json` 是汇总，`results-*.zip` 里是匿名逐条状态、数值 reward 和阶段耗时。原始题目、日志正文和 agent 轨迹保留在运行环境。

### 保存一个截止快照

Linux 上已有 Harbor 日志时，用标准库直接生成 JSON。日期和期望数量应换成对应批次的值。

```bash
python3 collect_results.py "$LOG_DIR" \
  --agent claude-code \
  --since 2026-12-08T05:18:35Z \
  --until 2026-12-08T07:20:00Z \
  --expected 1000 > results.json
```

从 Windows 采集时，`capture-snapshot.ps1` 通过 SSH 运行同一个只读统计脚本，在本地输出汇总 JSON 和 ZIP。主机和远端路径由调用时传入。

```powershell
.\capture-snapshot.ps1 -SshHost $SshHost -RemoteLogDir $RemoteLogDir -BatchStartUtc '2026-12-08T05:18:35Z' -CutoffUtc '2026-12-08T07:20:00Z' -Label '1520' -Expected 1000
```

## 用普通 Terminal 修复题验证端到端链路

以下示例只下载 `candidate-0036-software-data-engineering`。这是一个 Snakemake 工作流修复任务。此前在本地 Qwen4 上，mini-swe-agent 和 Claude Code 都取得了 1.0 reward。

### 1. 准备仓库、依赖和样本

在当前目录执行。需要 Docker、uv、git、curl 和 jq，以及一套可从宿主机和任务容器访问的本地推理服务。

```bash
VALIDATION_DIR="$PWD"
WORK="$PWD/terminal-smoke"
UNI_AGENT="$WORK/uni-agent"
mkdir -p "$WORK"

git clone --branch dsv4f_recipe https://github.com/verl-project/uni-agent.git "$UNI_AGENT"
git -C "$UNI_AGENT" checkout --detach 57968542cab253bb02db7c323b20431eb899c538
uv python install 3.12
uv venv --python 3.12 "$WORK/venv"
PY="$WORK/venv/bin/python"
uv pip install --python "$PY" torch --index-url https://download.pytorch.org/whl/cpu
uv pip install --python "$PY" -e "$UNI_AGENT" ray datasets \
  'harbor @ git+https://github.com/harbor-framework/harbor.git@dba6b9de4bd014d0a9d430b6eb85f6a4ed883b35'

uv tool run --from huggingface_hub hf download \
  dyyyyyyyy/mimo-v26-rl-oss-code-terminal-harbor \
  --repo-type dataset \
  --revision 5c2daf06daf877894547b49ad06203dfa0e0be64 \
  --include 'tasks/candidate-0036-software-data-engineering/**' \
  --local-dir "$WORK/terminal"
```

### 2. 生成单行 Parquet

```bash
cd "$UNI_AGENT"
"$PY" examples/dsv4_rl/prepare_data.py \
  --task-name mimo \
  --task-root "$WORK/terminal/tasks" \
  --output "$WORK/terminal.parquet"

"$PY" -c 'import sys; import pyarrow.parquet as p; n = p.ParquetFile(sys.argv[1]).metadata.num_rows; assert n == 1, n; print(n)' \
  "$WORK/terminal.parquet"
```

### 3. 连接现有推理服务并运行一条任务

把 BASE 换成服务地址。服务启用了认证时，使用其实际 API key。Harbor 负责创建和清理本条任务的 Docker 容器。

```bash
BASE=http://172.17.0.1:8000
export API_KEY=EMPTY
export RAY_ENABLE_UV_RUN_RUNTIME_ENV=0
curl -fsS "$BASE/health"
MODEL_ID="$(curl -fsS "$BASE/v1/models" \
  -H "Authorization: Bearer $API_KEY" | jq -er '.data[0].id')"

NUM_WORKERS=1 "$PY" examples/inference/parallel_infer_api.py \
  --data-path "$WORK/terminal.parquet" \
  --task-config "$VALIDATION_DIR/mini-terminal.yaml" \
  --base-url "$BASE/v1" \
  --model "openai/$MODEL_ID" \
  --limit 1 --concurrency 1 --n 1 \
  --log-dir "$WORK/logs" \
  --result-path "$WORK/terminal-result.json"
```

mini-swe-agent 使用 [mini-terminal.yaml](mini-terminal.yaml)。普通 Terminal 题也可以改用 [claude-terminal.yaml](claude-terminal.yaml)，模型入口需支持 Claude Code 使用的 Anthropic Messages API。运行前用自己的服务地址和认证设置检查该接口。

### 4. 查看结果

终端的 inference summary 显示通过、判错、超时或错误及平均 reward。`terminal-result.json` 是推理汇总。每个 `external-*` 目录的 `harbor/result.json` 保存阶段时间和判分；`harbor/agent/trajectory.json` 保存该 Terminal trial 的轨迹。

[Uni-Agent 数据准备与训练说明](https://github.com/verl-project/uni-agent/blob/dsv4f_recipe/examples/dsv4_rl/README.md)

[普通 Terminal 跨机器续跑](TERMINAL-RESUME.md)和[已核对的判分索引](terminal-results-index.json)。
