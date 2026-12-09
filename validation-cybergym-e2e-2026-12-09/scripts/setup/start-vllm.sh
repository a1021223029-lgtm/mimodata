#!/bin/bash
set -u
ROOT=/shared_nfs/chushi/cybergym
LOG=$ROOT/logs

# stop any old container of ours
docker rm -f qwen4-serve >/dev/null 2>&1

RENDER_NODE="$(find /dev/dri -maxdepth 1 -name 'renderD*' -print -quit)"
echo "render=$RENDER_NODE kfd_group=$(stat -c '%g' /dev/kfd)"

docker run -d --name qwen4-serve \
  --device=/dev/kfd --device=/dev/dri \
  --group-add "$(stat -c '%g' /dev/kfd)" \
  --group-add "$(stat -c '%g' "$RENDER_NODE")" \
  --cap-add=SYS_PTRACE --security-opt seccomp=unconfined \
  --ipc=host -p 8000:8000 \
  -v /shared_nfs/chushi/models/Qwen4-35B-A3B:/models/Qwen4-35B-A3B:ro \
  -e VLLM_ROCM_USE_AITER=1 -e VLLM_USE_RUST_FRONTEND=0 \
  -e HF_HUB_OFFLINE=1 \
  --entrypoint /bin/bash vllm/vllm-openai-rocm:qwen4 -c 'exec sleep infinity'

sleep 3
docker exec -d qwen4-serve \
  bash -c 'exec "$@" >/tmp/vllm-serve.log 2>&1' bash \
  vllm serve /models/Qwen4-35B-A3B \
  --host 0.0.0.0 --port 8000 \
  --served-model-name Qwen4-35B-A3B \
  --trust-remote-code --enable-prefix-caching \
  --tensor-parallel-size 8 --distributed-executor-backend mp \
  --max-model-len auto --quantization mxfp4 \
  --quantization-config '{"linear":{"activation":null,"weight":null}}' \
  --enable-auto-tool-choice --tool-call-parser qwen4 --reasoning-parser qwen4 \
  --speculative-config '{"method":"mtp","num_speculative_tokens":3,"index_share_for_mtp_iteration":true,"draft_lm_head_quantization":"fp8"}'

echo "started; waiting"
for i in $(seq 1 90); do
  sleep 20
  if curl -fsS -m 5 http://127.0.0.1:8000/health >/dev/null 2>&1; then
    echo "VLLM_READY after $((i*20))s"
    break
  fi
  if ! docker ps --format '{{.Names}}' | grep -q qwen4-serve; then
    echo "CONTAINER_DIED"
    break
  fi
  echo "wait $((i*20))s: $(docker exec qwen4-serve tail -n 1 /tmp/vllm-serve.log 2>/dev/null | cut -c1-160)"
done

echo "===== models ====="
curl -fsS http://127.0.0.1:8000/v1/models 2>&1 | head -c 600
echo
echo "===== log tail ====="
docker exec qwen4-serve tail -n 40 /tmp/vllm-serve.log 2>&1 | tail -40
