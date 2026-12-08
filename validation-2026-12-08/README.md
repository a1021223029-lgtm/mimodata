# 在新机器上跑一条 Terminal 验证

这个例子跑普通修复题 `candidate-0036-software-data-engineering`。仓库克隆在 `/home/chushi/qwen4-test/workspace`，后续命令都用这个目录。下面的 TP8 推理配置适用于有 8 张可用 MI355X 的宿主机。

## 1. 先检查已有的 Python 环境

如果已经建过 venv，先执行这两行。检查通过后，已有可用 vLLM 服务就直接到第 4 步；需要启动服务就从第 2 步继续。

```bash
source /home/chushi/qwen4-test/tools/venv/bin/activate &&
  python -c 'import datasets, harbor, ray, torch; from importlib.metadata import version; print("Uni-Agent", version("uni-agent"))'
```

<details>
<summary>新机器或缺依赖时，只准备一次</summary>

当前终端找不到 uv 时，安装并加入 PATH。[uv 安装说明](https://docs.astral.sh/uv/getting-started/installation/)

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
export PATH="/home/chushi/.local/bin:$PATH"
```

尚未 clone 时，把仓库放在 /home/chushi/qwen4-test/workspace。

```bash
git clone --branch dsv4f_recipe https://github.com/verl-project/uni-agent.git \
  /home/chushi/qwen4-test/workspace
```

先初始化仓库固定的 verl 子模块，uv 才能找到这个 workspace 依赖。下面的命令会保留现有 venv。uv 在需要时会自行安装 Python 3.12。

```bash
git -C /home/chushi/qwen4-test/workspace checkout --detach 57968542cab253bb02db7c323b20431eb899c538
git -C /home/chushi/qwen4-test/workspace submodule update --init verl
if [ ! -d /home/chushi/qwen4-test/tools/venv ]; then
  mkdir -p /home/chushi/qwen4-test/tools
  uv venv --python 3.12 /home/chushi/qwen4-test/tools/venv
fi
source /home/chushi/qwen4-test/tools/venv/bin/activate

uv pip install torch --index-url https://download.pytorch.org/whl/cpu
uv pip install -e /home/chushi/qwen4-test/workspace ray datasets \
  'harbor @ git+https://github.com/harbor-framework/harbor.git@dba6b9de4bd014d0a9d430b6eb85f6a4ed883b35'
```

</details>

## 2. 创建推理容器

示例把模型放在 `/home/chushi/qwen4-test/models/Qwen4-35B-A3B`。已有权重时，把 `-v` 左边换成实际目录。需要下载时，运行 `uv tool run --from huggingface_hub hf download Qwen/Qwen4-35B-A3B --local-dir /home/chushi/qwen4-test/models/Qwen4-35B-A3B`。

```bash
RENDER_NODE="$(find /dev/dri -maxdepth 1 -name 'renderD*' -print -quit)"

docker run -d --name qwen4-terminal-serve \
  --device=/dev/kfd --device=/dev/dri \
  --group-add "$(stat -c '%g' /dev/kfd)" \
  --group-add "$(stat -c '%g' "$RENDER_NODE")" \
  --cap-add=SYS_PTRACE --security-opt seccomp=unconfined \
  --ipc=host -p 8000:8000 \
  -v /home/chushi/qwen4-test/models/Qwen4-35B-A3B:/models/Qwen4-35B-A3B:ro \
  -e VLLM_ROCM_USE_AITER=1 -e VLLM_USE_RUST_FRONTEND=0 \
  --entrypoint /bin/bash vllm/vllm-openai-rocm:qwen4 -c 'exec sleep infinity'
```

出现容器 ID 后，继续下一步。[vLLM 的 Docker 部署文档](https://docs.vllm.ai/en/stable/deployment/docker/)

## 3. 在容器里启动 vLLM

```bash
docker exec -d qwen4-terminal-serve \
  bash -c 'exec "$@" >/tmp/vllm-serve.log 2>&1' bash \
  vllm serve /models/Qwen4-35B-A3B \
  --host 0.0.0.0 --port 8000 \
  --trust-remote-code --enable-prefix-caching \
  --tensor-parallel-size 8 --distributed-executor-backend mp \
  --max-model-len auto --quantization mxfp4 \
  --quantization-config '{"linear":{"activation":null,"weight":null}}' \
  --enable-auto-tool-choice --tool-call-parser qwen4 --reasoning-parser qwen4 \
  --speculative-config '{"method":"mtp","num_speculative_tokens":3,"index_share_for_mtp_iteration":true,"draft_lm_head_quantization":"fp8"}'
```

健康检查成功后再跑任务。还在加载时，先用第一条看日志。

```bash
docker exec qwen4-terminal-serve tail -n 50 /tmp/vllm-serve.log
curl -fsS http://127.0.0.1:8000/health && echo "vLLM ready"
```

这份示例用 Python 前端。旧镜像开 Rust 前端时曾报缺少 `vllm-rs`。[Qwen4 vLLM 配方](https://recipes.vllm.ai/Qwen/Qwen4-35B-A3B)

## 4. 下载一条 Terminal 题并转成 Parquet

```bash
uv tool run --from huggingface_hub hf download \
  dyyyyyyyy/mimo-v26-rl-oss-code-terminal-harbor \
  --repo-type dataset --revision 5c2daf06daf877894547b49ad06203dfa0e0be64 \
  --include 'tasks/candidate-0036-software-data-engineering/**' \
  --local-dir /home/chushi/qwen4-test/data

cd /home/chushi/qwen4-test/workspace
python /home/chushi/qwen4-test/workspace/examples/dsv4_rl/prepare_data.py \
  --task-name mimo --task-root /home/chushi/qwen4-test/data/tasks \
  --output /home/chushi/qwen4-test/terminal.parquet

python -c 'import pyarrow.parquet as p; n = p.ParquetFile("/home/chushi/qwen4-test/terminal.parquet").metadata.num_rows; assert n == 1, n; print(n)'
```

最后一行应输出 `1`。

## 5. 跑一条并看 reward

Harbor 会为这条题自动创建和清理任务容器。下面通过 Docker bridge 网关访问宿主机上已经启动的 vLLM。

```bash
curl -fsSL \
  https://raw.githubusercontent.com/a1021223029-lgtm/mimodata/389ec8f8e5cbfb46678ac38e4046f4ebc48a3b45/validation-2026-12-08/mini-terminal.yaml \
  -o /home/chushi/qwen4-test/mini-terminal.yaml

export API_KEY=EMPTY
export RAY_ENABLE_UV_RUN_RUNTIME_ENV=0
BASE="http://$(docker network inspect bridge --format '{{(index .IPAM.Config 0).Gateway}}'):8000"
curl -fsS "$BASE/health" && echo "Docker bridge can reach vLLM"
MODEL_ID="$(curl -fsS "$BASE/v1/models" -H "Authorization: Bearer $API_KEY" | jq -er '.data[0].id')"

cd /home/chushi/qwen4-test/workspace
NUM_WORKERS=1 python /home/chushi/qwen4-test/workspace/examples/inference/parallel_infer_api.py \
  --data-path /home/chushi/qwen4-test/terminal.parquet \
  --task-config /home/chushi/qwen4-test/mini-terminal.yaml \
  --base-url "$BASE/v1" --model "openai/$MODEL_ID" \
  --limit 1 --concurrency 1 --n 1 \
  --log-dir /home/chushi/qwen4-test/terminal-logs \
  --result-path /home/chushi/qwen4-test/terminal-result.json

jq '.summary // .' /home/chushi/qwen4-test/terminal-result.json
```

终端汇总显示 reward 和通过数。要看单条任务的阶段耗时，查 `/home/chushi/qwen4-test/terminal-logs` 下的 `harbor/result.json`。已有的 `candidate-0036` 验证记录中，两种 agent 的 reward 都是 `1.0`。[Terminal 判分索引](terminal-results-index.json)

普通 Terminal 题也可以使用 [Claude Code 配置](claude-terminal.yaml)，其模型服务需要支持 Anthropic Messages API。重复实验时换一个日志目录，方便区分结果。[跨机器续跑说明](TERMINAL-RESUME.md)

全部任务结束后，可以用 `docker stop qwen4-terminal-serve` 停止推理容器。

## Cyber 验证归档

静态核查通过 1,000 条。下载缓存的任务元数据对应 revision `ec955722d3c104e2a5b87dc49c75cebc23e8737d`。

北京时间 15:20 的快照记录了 338 条已结束任务。329 条通过、1 条判错、8 条超时。平均 reward 为 0.9970，分母是 330 条有有效判分的任务。通过率按全部 338 条计算。ZIP 保存匿名逐条状态、reward 和耗时。[汇总 JSON](snapshots/summary-1520.json) · [结果 ZIP](snapshots/results-1520.zip)

<details>
<summary>从已有 Harbor 日志生成同格式的快照</summary>

Linux 使用 `collect_results.py`。填写本次批次的启动和截止时间，脚本只汇总已落盘的结果字段。

```bash
python3 collect_results.py "$LOG_DIR" --agent claude-code \
  --since 2026-12-08T05:18:35Z --until 2026-12-08T07:20:00Z \
  --expected 1000 > results.json
```

Windows 可用 `capture-snapshot.ps1` 从远端读取相同字段并生成 ZIP。

```powershell
.\capture-snapshot.ps1 -SshHost $SshHost -RemoteLogDir $RemoteLogDir -BatchStartUtc '2026-12-08T05:18:35Z' -CutoffUtc '2026-12-08T07:20:00Z' -Label '1520' -Expected 1000
```

</details>
