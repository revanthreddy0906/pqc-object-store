#!/usr/bin/env bash
# Waits until the unattended session on client 0 ends, fetches the results and deallocates the
# machines. Also ends (without stopping anything) if the machines stop early or after 10 hours.
#   wait-session.sh SESSION
set -uo pipefail
cd "$(dirname "$0")/../.."
SESSION=${1:?session}; AZ_SH=infra/azure/pqc-azure.sh; KEY="$HOME/.ssh/pqc-azure"
export AZURE_CORE_ONLY_SHOW_ERRORS=true
host="$(az vm show -d -g "${PQC_GROUP:-pqc-bench}" -n client0 --query publicIps -o tsv)"
remote() { ssh -i "$KEY" -o ConnectTimeout=15 -o BatchMode=yes "ubuntu@$host" "$@"; }

for _ in $(seq 200); do          # 200 x 3 minutes = 10 hours
  if remote "grep -q '=== session $SESSION finished' pqc/experiments/bench.log"; then
    remote "grep -E 'FAILED|INVALID|^VALID|invalid\)|Traceback' pqc/experiments/bench.log | sort | uniq -c"
    # A slow download must not be cut off by the 10-minute auto-stop; the 60-minute idle stop,
    # the 10-hour limit and Azure's own shutdown all stay active.
    remote 'kill "$(cat /tmp/pqc-autostop.pid)"' || true
    for _ in 1 2 3; do           # stop the machines only once a full copy is here
      out="$($AZ_SH fetch 2>&1)"; echo "$out"
      if [[ "$out" != *warning* ]]; then $AZ_SH stop; echo "SESSION DONE"; exit 0; fi
    done
    echo "FETCH FAILED: the machines stop by themselves; their disks keep the results"; exit 1
  fi
  state="$(az vm show -d -g "${PQC_GROUP:-pqc-bench}" -n client0 --query powerState -o tsv 2>/dev/null)"
  if [[ -n "$state" && "$state" != "VM running" ]]; then echo "CLIENT STOPPED EARLY: $state"; exit 1; fi
  sleep 180
done
echo "TIMED OUT"; exit 1
