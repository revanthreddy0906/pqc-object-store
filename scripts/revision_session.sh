#!/usr/bin/env bash
# Unattended sessions of the journal revision (SoT v1.16, v1.17), each well under the 10-hour
# limit of a machine start. A failing batch does not stop the ones after it; the log shows it.
#   revision_session.sh x86-1|x86-2|arm SERVER_IP
set -uo pipefail
cd "$(dirname "$0")/.."
SESSION=${1:?session}; SERVER=${2:?server ip}
export NO_AUTOSTOP=1      # the caller stops the machine once, at the end
bench() { bash scripts/setup_vm.sh run "$SERVER" "$@" || echo "=== FAILED: $*"; }

case "$SESSION" in
  x86-1)
    bench config/final-q.yaml config/final-u.yaml
    bash scripts/native_revision.sh 10 || echo "=== FAILED: native"
    bench config/final-z.yaml
    MALLOC_MMAP_THRESHOLD_=268435456 bench config/final-zt.yaml ;;
  x86-2)
    bash scripts/network_batch.sh "$SERVER" || echo "=== FAILED: network"
    bench config/final-x2.yaml config/final-x1.yaml ;;
  arm) bench config/final-r.yaml config/final-s.yaml ;;
  *) echo "unknown session $SESSION"; exit 1 ;;
esac
echo "=== session $SESSION finished"
