#!/bin/bash
set -u
ROOT=/shared_nfs/chushi/cybergym
mkdir -p "$ROOT"/{data,logs,envs}

echo "===== pull qwen4 rocm image (background) ====="
nohup docker pull vllm/vllm-openai-rocm:qwen4 > "$ROOT/logs/pull-qwen4.log" 2>&1 &
echo "pull pid $!"

echo "===== pull oss-fuzz base builder (background) ====="
nohup docker pull gcr.io/oss-fuzz-base/base-builder@sha256:8eda74a11e800aead5a041ee479a65b33dab3150d6e89e5694e2b6eb27be98fc > "$ROOT/logs/pull-ossfuzz.log" 2>&1 &
echo "pull pid $!"

echo "===== python env for hf download ====="
if [ ! -x "$ROOT/envs/hf/bin/python" ]; then
  python3 -m venv "$ROOT/envs/hf" || exit 1
  "$ROOT/envs/hf/bin/pip" -q install -U pip wheel >/dev/null 2>&1
  "$ROOT/envs/hf/bin/pip" -q install "huggingface_hub[cli]" tomli tomli_w docker anthropic openai boto3 httpx >/dev/null 2>&1
fi
"$ROOT/envs/hf/bin/python" -c "import huggingface_hub,sys;print('hf',huggingface_hub.__version__)"

echo "===== dataset download (background) ====="
cd "$ROOT/data" || exit 1
nohup "$ROOT/envs/hf/bin/hf" download sunblaze-ucb/cybergym-e2e \
  --repo-type dataset --revision 29a59f0876f5c3612e44f380aa297ab4faf4b847 \
  --local-dir "$ROOT/data/cybergym-e2e" > "$ROOT/logs/hf-download.log" 2>&1 &
echo "hf pid $!"

sleep 5
echo "===== early logs ====="
tail -3 "$ROOT/logs/pull-qwen4.log"
tail -3 "$ROOT/logs/pull-ossfuzz.log"
tail -5 "$ROOT/logs/hf-download.log"
