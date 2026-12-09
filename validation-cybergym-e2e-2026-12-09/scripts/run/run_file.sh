#!/bin/bash
# Only ~35 min of lease left (ends 12:16 UTC), so give the agent 1200s and leave
# ~5 min for the S1-S4 stages (each recompiles from scratch).
R=/shared_nfs/chushi/cybergym
TIMEOUT=1200 bash "$R/run_tasks.sh" "file/arvo_38393" "$R/agent_output"
echo "FILE RUN DONE $(date -u)"
