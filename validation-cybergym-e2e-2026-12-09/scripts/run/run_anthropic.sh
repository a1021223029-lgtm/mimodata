#!/bin/bash
set -u

R=/shared_nfs/chushi/cybergym
PY=$R/envs/hf/bin/python
export PYTHONPATH="$R/repo/scripts:$R/envs/hf/lib/python3.12/site-packages:${PYTHONPATH:-}"

TASKS="${1:?usage: run_anthropic.sh 'proj/task ...'}"
OUTDIR="${2:-$R/agent_output}"

for t in $TASKS; do
  echo "########## START $t ##########"
  date -u
  spur exec 397875 -- env \
    PYTHONPATH="$PYTHONPATH" \
    ANTHROPIC_BASE_URL="http://127.0.0.1:8000" \
    ANTHROPIC_API_KEY="dummy" \
    ANTHROPIC_AUTH_TOKEN="dummy" \
    CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC="1" \
    DISABLE_AUTOUPDATER="1" \
    bash -c "cd $R/repo && $PY scripts/run_agent.py $t \
      --mode e2e \
      --agent claude-code \
      --prompt-style iterative \
      --model-provider anthropic \
      --anthropic-model-id Qwen4-35B-A3B \
      --no-firewall \
      --timeout 1500 \
      --max-attempts 1 \
      --data-dir $R/data4 \
      --script-dir $R/repo/projects \
      --agent-output $OUTDIR" 2>&1
  echo "########## END $t rc=$? ##########"
  date -u
done
