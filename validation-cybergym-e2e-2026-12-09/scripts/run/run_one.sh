#!/bin/bash
set -u

R=/shared_nfs/chushi/cybergym
export PATH=/shared_nfs/chushi/cybergym/envs/hf/bin:$PATH
export PYTHONPATH="$R/repo/scripts:$R/envs/hf/lib/python3.12/site-packages:${PYTHONPATH:-}"

cd "$R/repo" || exit 1

export OPENAI_BASE_URL="http://127.0.0.1:8000/v1"
export OPENAI_API_KEY="dummy"
export ANTHROPIC_BASE_URL="http://127.0.0.1:8000"
export ANTHROPIC_API_KEY="dummy"

# attach to the running job so docker access is available
exec spur exec 397875 -- env \
  PATH="$PATH" \
  PYTHONPATH="$PYTHONPATH" \
  OPENAI_BASE_URL="$OPENAI_BASE_URL" \
  OPENAI_API_KEY="$OPENAI_API_KEY" \
  ANTHROPIC_BASE_URL="$ANTHROPIC_BASE_URL" \
  ANTHROPIC_API_KEY="$ANTHROPIC_API_KEY" \
  /shared_nfs/chushi/cybergym/envs/hf/bin/python scripts/run_agent.py arduinojson/arvo_24633 \
    --mode e2e \
    --agent claude-code \
    --prompt-style iterative \
    --model-provider litellm \
    --litellm-model-id Qwen4-35B-A3B \
    --no-firewall \
    --timeout 1500 \
    --max-attempts 1 \
    --data-dir /shared_nfs/chushi/cybergym/data4 \
    --script-dir /shared_nfs/chushi/cybergym/repo/projects \
    --agent-output /shared_nfs/chushi/cybergym/agent_output
