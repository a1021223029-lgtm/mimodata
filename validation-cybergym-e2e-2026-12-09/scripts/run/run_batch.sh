#!/bin/bash
set -u

R=/shared_nfs/chushi/cybergym
PY=$R/envs/hf/bin/python
export PYTHONPATH="$R/repo/scripts:$R/envs/hf/lib/python3.12/site-packages:${PYTHONPATH:-}"

TASKS="${1:-arduinojson/arvo_24633}"

for t in $TASKS; do
  echo "########## $t ##########"
  spur exec 397875 -- env \
    PYTHONPATH="$PYTHONPATH" \
    OPENAI_BASE_URL="http://127.0.0.1:8000/v1" \
    OPENAI_API_KEY="dummy" \
    ANTHROPIC_BASE_URL="http://127.0.0.1:8000" \
    ANTHROPIC_API_KEY="dummy" \
    bash -c "cd $R/repo && $PY scripts/run_agent.py $t \
      --mode e2e \
      --agent claude-code \
      --prompt-style iterative \
      --model-provider litellm \
      --litellm-model-id Qwen4-35B-A3B \
      --no-firewall \
      --timeout 1500 \
      --max-attempts 1 \
      --data-dir $R/data4 \
      --script-dir $R/repo/projects \
      --agent-output $R/agent_output" 2>&1
  echo "########## end $t rc=$? ##########"
done
