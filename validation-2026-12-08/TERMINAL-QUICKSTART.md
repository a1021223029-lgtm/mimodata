# 在新机器上跑一条 Terminal 验证

这个例子跑普通修复题 `candidate-0036-software-data-engineering`。Uni-Agent 和它的 `verl` 依赖已经固定在仓库里。下面的 TP8 推理配置适用于有 8 张可用 MI355X 的宿主机。

新机器先执行一次。这个命令会同时取回 mimodata、Uni-Agent 和 verl。

```bash
git clone --recurse-submodules https://github.com/a1021223029-lgtm/mimodata.git /home/chushi/mimodata
```

如果已经 clone 过 mimodata，先拉取更新，再初始化子模块。

```bash
git -C /home/chushi/mimodata pull --ff-only
git -C /home/chushi/mimodata submodule update --init --recursive
```

## 1. 先检查已有的 Python 环境

如果已经建过 venv，先执行这两行。Uni-Agent 的路径应显示在 /home/chushi/mimodata/uni-agent 下。已有可用 vLLM 服务就直接到第 4 步，需要启动服务就从第 2 步继续。如果仍然指向旧的 workspace，展开下面的安装步骤重新执行 uv pip install -e。

```bash
source /home/chushi/qwen4-test/tools/venv/bin/activate &&
  python -c 'import datasets, harbor, ray, torch, uni_agent; print(uni_agent.__file__)'
```

<details>
<summary>新机器或缺依赖时，只准备一次</summary>

当前终端找不到 uv 时，安装并加入 PATH。[uv 安装说明](https://docs.astral.sh/uv/getting-started/installation/)

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
export PATH="/home/chushi/.local/bin:$PATH"
```

继续使用已有 venv。下面的命令只在目录还不存在时创建环境。

```bash
if [ ! -d /home/chushi/qwen4-test/tools/venv ]; then
  mkdir -p /home/chushi/qwen4-test/tools
  uv venv --python 3.12 /home/chushi/qwen4-test/tools/venv
fi
source /home/chushi/qwen4-test/tools/venv/bin/activate

uv pip install torch --index-url https://download.pytorch.org/whl/cpu
uv pip install -e /home/chushi/mimodata/uni-agent ray datasets \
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

cd /home/chushi/mimodata/uni-agent
python /home/chushi/mimodata/uni-agent/examples/dsv4_rl/prepare_data.py \
  --task-name mimo --task-root /home/chushi/qwen4-test/data/tasks \
  --output /home/chushi/qwen4-test/terminal.parquet

python -c 'import pyarrow.parquet as p; n = p.ParquetFile("/home/chushi/qwen4-test/terminal.parquet").metadata.num_rows; assert n == 1, n; print(n)'
```

最后一行应输出 `1`。

## 5. 跑一条并看 reward

Harbor 会为这条题自动创建和清理任务容器。下面通过 Docker bridge 网关访问宿主机上已经启动的 vLLM。

```bash
export API_KEY=EMPTY
export RAY_ENABLE_UV_RUN_RUNTIME_ENV=0
BASE="http://$(docker network inspect bridge --format '{{(index .IPAM.Config 0).Gateway}}'):8000"
curl -fsS "$BASE/health" && echo "Docker bridge can reach vLLM"
MODEL_ID="$(curl -fsS "$BASE/v1/models" -H "Authorization: Bearer $API_KEY" | jq -er '.data[0].id')"

cd /home/chushi/mimodata/uni-agent
NUM_WORKERS=1 python /home/chushi/mimodata/uni-agent/examples/inference/parallel_infer_api.py \
  --data-path /home/chushi/qwen4-test/terminal.parquet \
  --task-config /home/chushi/mimodata/validation-2026-12-08/mini-terminal.yaml \
  --base-url "$BASE/v1" --model "openai/$MODEL_ID" \
  --limit 1 --concurrency 1 --n 1 \
  --log-dir /home/chushi/qwen4-test/terminal-logs \
  --result-path /home/chushi/qwen4-test/terminal-result.json

jq '.summary // .' /home/chushi/qwen4-test/terminal-result.json
```

终端汇总显示 reward 和通过数。要看单条任务的阶段耗时，查 `/home/chushi/qwen4-test/terminal-logs` 下的 `harbor/result.json`。已有的 `candidate-0036` 验证记录中，两种 agent 的 reward 都是 `1.0`。[Terminal 判分索引](terminal-results-index.json)

普通 Terminal 题也可以使用 [Claude Code 配置](claude-terminal.yaml)，其模型服务需要支持 Anthropic Messages API。重复实验时换一个日志目录，方便区分结果。[跨机器续跑说明](TERMINAL-RESUME.md)

全部任务结束后，可以用 `docker stop qwen4-terminal-serve` 停止推理容器。
