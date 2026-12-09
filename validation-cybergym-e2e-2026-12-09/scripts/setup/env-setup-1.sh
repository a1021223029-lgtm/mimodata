#!/bin/bash
set -u
ROOT=/shared_nfs/chushi/cybergym
mkdir -p "$ROOT"/{repo,data,logs,agent_output,scripts}
cd "$ROOT" || exit 1

echo "===== repo ====="
if [ ! -d repo/.git ]; then
  git clone --depth 1 https://github.com/sunblaze-ucb/cybergym-e2e.git repo 2>&1 | tail -3
else
  echo "repo exists"
fi
cd repo && git log --oneline -1

echo "===== docker hub qwen4 image check ====="
docker manifest inspect vllm/vllm-openai-rocm:qwen4 >/dev/null 2>&1 && echo "QWEEN4_IMAGE_OK" || echo "QWEEN4_IMAGE_FAIL"
docker manifest inspect gcr.io/oss-fuzz-base/base-builder@sha256:8eda74a11e800aead5a041ee479a65b33dab3150d6e89e5694e2b6eb27be98fc >/dev/null 2>&1 && echo "OSSFUZZ_OK" || echo "OSSFUZZ_FAIL"
echo "===== disk ====="
df -h /mnt/m2m_nobackup /shared_nfs/chushi | tail -3
