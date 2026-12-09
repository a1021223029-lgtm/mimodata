#!/bin/bash
# Run cybergym-e2e tasks against the local vLLM, parking the GEMM keeper for the
# whole time a task is running so the two never compete for the GPU.
set -u

R=/shared_nfs/chushi/cybergym
PY=$R/envs/hf/bin/python
PAUSE=$R/gemm_pause
export PYTHONPATH="$R/repo/scripts:$R/envs/hf/lib/python3.12/site-packages:${PYTHONPATH:-}"

TASKS="${1:?usage: run_tasks.sh 'proj/task ...' [outdir]}"
OUTDIR="${2:-$R/agent_output}"
TIMEOUT="${TIMEOUT:-1800}"

# vLLM is published on the host; containers sit on the default bridge and reach
# it at the gateway, not 127.0.0.1.
#
# CLAUDE_CODE_EFFORT_LEVEL is required: without it the CLI sends
# reasoning_effort="medium", which this vLLM's Anthropic shim rejects.
for t in $TASKS; do
  echo "########## START $t ##########"
  date -u
  touch "$PAUSE"          # stop the filler GEMM while the task holds the GPU
  sleep 4

  spur exec 397875 -- env \
    PYTHONPATH="$PYTHONPATH" \
    ANTHROPIC_BASE_URL="http://172.17.0.1:8000" \
    ANTHROPIC_API_KEY="dummy" \
    CLAUDE_CODE_EFFORT_LEVEL="high" \
    CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC="1" \
    DISABLE_AUTOUPDATER="1" \
    bash -c "cd $R/repo && $PY scripts/run_agent.py $t \
      --mode e2e \
      --agent claude-code \
      --prompt-style iterative \
      --model-provider anthropic \
      --anthropic-model-id Qwen4-35B-A3B \
      --no-firewall \
      --timeout $TIMEOUT \
      --max-attempts 1 \
      --data-dir $R/data4 \
      --script-dir $R/repo/projects \
      --agent-output $OUTDIR" 2>&1
  rc=$?

  rm -f "$PAUSE"          # task done: filler GEMM may take the GPU again
  echo "########## END $t rc=$rc ##########"
  date -u
done
