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

以下命令在 GPU 宿主机的 Bash 中运行。推理示例使用 AMD MI355X、TP8 和本地 Qwen4-35B-A3B 权重，需要 8 张可用 GPU。Docker、uv、git、curl 和 jq 应已安装。

### 1. 创建推理容器

下面直接写出这次实跑的绝对路径。各步骤在同一个 Bash 终端执行。换机器时，把 `/local_nvme/chushi/qwen4-terminal-0036` 统一换成新机器上实际的目录。模型目录应包含 `config.json`。如需下载权重，可运行 `uv tool run --from huggingface_hub hf download Qwen/Qwen4-35B-A3B --local-dir /local_nvme/chushi/qwen4-terminal-0036/models/Qwen4-35B-A3B`。

```bash
RENDER_NODE="$(find /dev/dri -maxdepth 1 -name 'renderD*' -print -quit)"

test -s "/local_nvme/chushi/qwen4-terminal-0036/models/Qwen4-35B-A3B/config.json"
test -c /dev/kfd
test -c "$RENDER_NODE"

docker run -d --name qwen4-terminal-serve \
  --device=/dev/kfd --device=/dev/dri \
  --group-add "$(stat -c '%g' /dev/kfd)" \
  --group-add "$(stat -c '%g' "$RENDER_NODE")" \
  --cap-add=SYS_PTRACE --security-opt seccomp=unconfined \
  --ipc=host -p 8000:8000 \
  -v "/local_nvme/chushi/qwen4-terminal-0036/models/Qwen4-35B-A3B:/models/Qwen4-35B-A3B:ro" \
  -e VLLM_ROCM_USE_AITER=1 \
  -e VLLM_USE_RUST_FRONTEND=0 \
  --entrypoint /bin/bash \
  vllm/vllm-openai-rocm:qwen4 -c 'exec sleep infinity'

docker inspect --format '{{.State.Status}}' qwen4-terminal-serve
```

此时只创建了容器并挂载 GPU 和本地权重。ROCm 设备和共享内存参数参考 [vLLM Docker 部署文档](https://docs.vllm.ai/en/stable/deployment/docker/)。

### 2. 在已有容器里启动 vLLM

在已有容器内后台启动 vLLM，后续步骤可继续用同一个终端。下面从 Qwen4 的 ROCm 配方改成 TP8 和本地权重路径，并保留 Python 前端。之前使用的镜像开启 Rust 前端时，曾因为缺少 `vllm-rs` 而退出。本例省略 `--monokernel`。

```bash
docker exec -d qwen4-terminal-serve \
  bash -c 'exec "$@" >/tmp/vllm-serve.log 2>&1' bash \
  vllm serve /models/Qwen4-35B-A3B \
  --host 0.0.0.0 --port 8000 \
  --trust-remote-code \
  --enable-prefix-caching \
  --tensor-parallel-size 8 \
  --distributed-executor-backend mp \
  --max-model-len auto \
  --quantization mxfp4 \
  --quantization-config '{"linear":{"activation":null,"weight":null}}' \
  --enable-auto-tool-choice \
  --tool-call-parser qwen4 \
  --reasoning-parser qwen4 \
  --speculative-config '{"method":"mtp","num_speculative_tokens":3,"index_share_for_mtp_iteration":true,"draft_lm_head_quantization":"fp8"}'
```

模型参数参考 [Qwen4 vLLM 配方](https://recipes.vllm.ai/Qwen/Qwen4-35B-A3B)。

### 3. 检查推理服务

模型加载期间，可以用 `docker exec qwen4-terminal-serve tail -n 100 /tmp/vllm-serve.log` 查看日志。等健康接口成功后，再读取模型 ID 并发送一条普通文本请求。以下示例使用未设置 API key 的本地服务。

```bash
LOCAL_BASE=http://127.0.0.1:8000
export API_KEY=EMPTY
curl -fsS "$LOCAL_BASE/health"
MODEL_ID="$(curl -fsS "$LOCAL_BASE/v1/models" \
  -H "Authorization: Bearer $API_KEY" | jq -er '.data[0].id')"

jq -nc --arg model "$MODEL_ID" \
  '{model: $model, messages: [{role: "user", content: "Reply with OK."}], max_tokens: 64}' \
  | curl -fsS "$LOCAL_BASE/v1/chat/completions" \
      -H "Authorization: Bearer $API_KEY" \
      -H 'Content-Type: application/json' \
      --data-binary @-
```

### 4. 准备仓库、依赖和样本

首次准备时执行下列命令。仓库、数据目录和 Python 环境都直接使用绝对路径。

```bash
mkdir -p "/local_nvme/chushi/qwen4-terminal-0036/workspace" "/local_nvme/chushi/qwen4-terminal-0036/tools" "/local_nvme/chushi/qwen4-terminal-0036/logs"
if [ ! -d "/local_nvme/chushi/qwen4-terminal-0036/workspace/uni-agent/.git" ]; then
  git clone --branch dsv4f_recipe https://github.com/verl-project/uni-agent.git "/local_nvme/chushi/qwen4-terminal-0036/workspace/uni-agent"
fi
git -C "/local_nvme/chushi/qwen4-terminal-0036/workspace/uni-agent" checkout --detach 57968542cab253bb02db7c323b20431eb899c538
uv python install 3.12
if [ ! -x "/local_nvme/chushi/qwen4-terminal-0036/tools/venv/bin/python" ]; then
  uv venv --python 3.12 "/local_nvme/chushi/qwen4-terminal-0036/tools/venv"
fi
export PATH="/local_nvme/chushi/qwen4-terminal-0036/tools/venv/bin:$PATH"
uv pip install --python "/local_nvme/chushi/qwen4-terminal-0036/tools/venv/bin/python" torch --index-url https://download.pytorch.org/whl/cpu
uv pip install --python "/local_nvme/chushi/qwen4-terminal-0036/tools/venv/bin/python" \
  -e "/local_nvme/chushi/qwen4-terminal-0036/workspace/uni-agent" ray datasets \
  'harbor @ git+https://github.com/harbor-framework/harbor.git@dba6b9de4bd014d0a9d430b6eb85f6a4ed883b35'

uv tool run --from huggingface_hub hf download \
  dyyyyyyyy/mimo-v26-rl-oss-code-terminal-harbor \
  --repo-type dataset \
  --revision 5c2daf06daf877894547b49ad06203dfa0e0be64 \
  --include 'tasks/candidate-0036-software-data-engineering/**' \
  --local-dir "/local_nvme/chushi/qwen4-terminal-0036/workspace/data"

if [ ! -s "/local_nvme/chushi/qwen4-terminal-0036/workspace/mini-docker.yaml" ]; then
  curl -fsSL \
    'https://raw.githubusercontent.com/a1021223029-lgtm/mimodata/389ec8f8e5cbfb46678ac38e4046f4ebc48a3b45/validation-2026-12-08/mini-terminal.yaml' \
    -o "/local_nvme/chushi/qwen4-terminal-0036/workspace/mini-docker.yaml"
fi
```

### 5. 生成单行 Parquet

```bash
cd "/local_nvme/chushi/qwen4-terminal-0036/workspace/uni-agent"
"/local_nvme/chushi/qwen4-terminal-0036/tools/venv/bin/python" \
  "/local_nvme/chushi/qwen4-terminal-0036/workspace/uni-agent/examples/dsv4_rl/prepare_data.py" \
  --task-name mimo \
  --task-root "/local_nvme/chushi/qwen4-terminal-0036/workspace/data/tasks" \
  --output "/local_nvme/chushi/qwen4-terminal-0036/workspace/terminal-candidate-0036.parquet"

"/local_nvme/chushi/qwen4-terminal-0036/tools/venv/bin/python" -c 'import sys; import pyarrow.parquet as p; n = p.ParquetFile(sys.argv[1]).metadata.num_rows; assert n == 1, n; print(n)' \
  "/local_nvme/chushi/qwen4-terminal-0036/workspace/terminal-candidate-0036.parquet"
```

### 6. 让 Harbor 启动任务容器并运行一条任务

把 BASE 换成任务容器也能访问的服务地址。同一台机器上的 Docker bridge 网关可以从下面的命令读取。Harbor 会用 `mini-terminal.yaml` 为该题创建和清理独立的任务容器，推理容器继续为任务提供模型接口。

```bash
BRIDGE_GATEWAY="$(docker network inspect bridge --format '{{(index .IPAM.Config 0).Gateway}}')"
BASE="http://$BRIDGE_GATEWAY:8000"
export RAY_ENABLE_UV_RUN_RUNTIME_ENV=0
curl -fsS "$BASE/health"
MODEL_ID="$(curl -fsS "$BASE/v1/models" \
  -H "Authorization: Bearer $API_KEY" | jq -er '.data[0].id')"

mkdir -p /local_nvme/chushi/qwen4-terminal-0036/logs/terminal-candidate-0036-readme

NUM_WORKERS=1 "/local_nvme/chushi/qwen4-terminal-0036/tools/venv/bin/python" \
  "/local_nvme/chushi/qwen4-terminal-0036/workspace/uni-agent/examples/inference/parallel_infer_api.py" \
  --data-path "/local_nvme/chushi/qwen4-terminal-0036/workspace/terminal-candidate-0036.parquet" \
  --task-config "/local_nvme/chushi/qwen4-terminal-0036/workspace/mini-docker.yaml" \
  --base-url "$BASE/v1" \
  --model "openai/$MODEL_ID" \
  --limit 1 --concurrency 1 --n 1 \
  --log-dir "/local_nvme/chushi/qwen4-terminal-0036/logs/terminal-candidate-0036-readme/rollouts" \
  --result-path "/local_nvme/chushi/qwen4-terminal-0036/logs/terminal-candidate-0036-readme/terminal-result.json"
```

mini-swe-agent 使用 [mini-terminal.yaml](mini-terminal.yaml)。普通 Terminal 题也可以改用 [claude-terminal.yaml](claude-terminal.yaml)，模型入口需支持 Claude Code 使用的 Anthropic Messages API。运行前用自己的服务地址和认证设置检查该接口。

### 7. 查看结果

终端的 inference summary 显示通过、判错、超时或错误及平均 reward。`terminal-result.json` 是推理汇总。每个 `external-*` 目录的 `harbor/result.json` 保存阶段时间和判分；`harbor/agent/trajectory.json` 保存该 Terminal trial 的轨迹。


```bash
jq '.summary // .' "/local_nvme/chushi/qwen4-terminal-0036/logs/terminal-candidate-0036-readme/terminal-result.json"
find "/local_nvme/chushi/qwen4-terminal-0036/logs/terminal-candidate-0036-readme/rollouts" -type f -path '*/harbor/result.json' -exec jq '{
  environment_setup, agent_setup, agent_execution, verifier,
  rewards: .verifier_result.rewards,
  exception_type: .exception_info.exception_type
}' {} \;
```

### 8. 结束本次测试

确认结果已经写出后，如果这个推理容器只为本次测试使用，可以在宿主机停止它：

```bash
docker stop qwen4-terminal-serve
```

[Uni-Agent 数据准备与训练说明](https://github.com/verl-project/uni-agent/blob/dsv4f_recipe/examples/dsv4_rl/README.md)

[普通 Terminal 跨机器续跑](TERMINAL-RESUME.md)和[已核对的判分索引](terminal-results-index.json)。
