#!/usr/bin/env bash
# Waits until every client of a several-client run (pqc-azure.sh run) has finished EXPERIMENT,
# fetches the results of all machines and deallocates them. Gives up after 4 hours and then
# fetches and deallocates as well.
#   wait-peers.sh EXPERIMENT CLIENT_COUNT
set -uo pipefail
cd "$(dirname "$0")/../.."
EXP=${1:?experiment id}; COUNT=${2:?clients}; AZ_SH=infra/azure/pqc-azure.sh; KEY="$HOME/.ssh/pqc-azure"
export AZURE_CORE_ONLY_SHOW_ERRORS=true
hosts=()
for ((i = 0; i < COUNT; i++)); do
  hosts+=("$(az vm show -d -g "${PQC_GROUP:-pqc-bench}" -n "client$i" --query publicIps -o tsv)")
done
remote() { local h=$1; shift; ssh -i "$KEY" -o ConnectTimeout=15 -o BatchMode=yes "ubuntu@$h" "$@"; }

result="TIMED OUT"
for _ in $(seq 120); do          # 120 x 2 minutes = 4 hours
  finished=0
  for h in "${hosts[@]}"; do     # the end marker must follow the start of this experiment
    remote "$h" "sed -n '/starting config\/$EXP.yaml/,\$p' pqc/experiments/bench.log | grep -q '=== all .* finished'" \
      && finished=$((finished + 1))
  done
  if (( finished == COUNT )); then result="ALL CLIENTS FINISHED"; break; fi
  sleep 120
done
echo "$result"
for h in "${hosts[@]}"; do
  remote "$h" "grep -E 'FAILED|INVALID|^VALID|invalid\)|Traceback' pqc/experiments/bench.log | sort | uniq -c"
  remote "$h" 'kill "$(cat /tmp/pqc-autostop.pid)"' 2>/dev/null || true
done
for _ in 1 2 3; do               # stop the machines only once a full copy is here
  out="$($AZ_SH fetch 2>&1)"; echo "$out"
  if [[ "$out" != *warning* ]]; then $AZ_SH stop; echo "SESSION DONE"; exit 0; fi
done
echo "FETCH FAILED: the machines stop by themselves; their disks keep the results"; exit 1
