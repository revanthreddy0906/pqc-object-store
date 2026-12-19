#!/usr/bin/env bash
# Batch W (SoT v1.16): emulated network conditions on the client's interface. Outgoing packets
# pass a netem qdisc; incoming ones are redirected to an ifb device with the same settings, so
# each direction gets half of the added round-trip time and the same loss or rate limit.
# Every condition is measured before its runs (round trip of small HTTP requests on an open
# connection, ping, iperf3) and always removed afterwards. Azure sends ping and connection set-up
# over a slower path than data, so the HTTP round trip is the one to report.
#   network_batch.sh SERVER_IP [measure]     measure = conditions only, no experiment
set -euo pipefail
cd "$(dirname "$0")/.."
SERVER=${1:?server ip}; ONLY=${2:-}
DEV="$(ip -o route get "$SERVER" | grep -o 'dev [^ ]*' | cut -d' ' -f2)"
OUT=experiments/baselines; mkdir -p "$OUT"

clear_net() {
  sudo tc qdisc del dev "$DEV" root 2>/dev/null || true
  sudo tc qdisc del dev "$DEV" ingress 2>/dev/null || true
  sudo tc qdisc del dev ifb0 root 2>/dev/null || true
}
trap clear_net EXIT

apply() {   # netem arguments for one direction; none = no emulation
  clear_net
  (( $# )) || return 0
  sudo modprobe ifb numifbs=1; sudo ip link set ifb0 up
  sudo tc qdisc add dev "$DEV" root netem limit 200000 "$@"
  sudo tc qdisc add dev "$DEV" handle ffff: ingress
  sudo tc filter add dev "$DEV" parent ffff: protocol ip u32 match ip src "$SERVER/32" \
    action mirred egress redirect dev ifb0
  sudo tc qdisc add dev ifb0 root netem limit 200000 "$@"
}

measure() {
  python3 scripts/http_rtt.py "$SERVER" 400 | tee "$OUT/http-rtt-$1.json"
  ping -c 50 -i 0.05 -q "$SERVER" | tail -2 | tee "$OUT/ping-$1.txt"
  iperf3 -c "$SERVER" -t 10 -P 8 -J > "$OUT/iperf3-$1-up.json" || true
  iperf3 -c "$SERVER" -t 10 -P 8 -R -J > "$OUT/iperf3-$1-down.json" || true
  jq -r --arg n "$1" '"\($n) download: \(.end.sum_received.bits_per_second/1e9*100|floor/100) Gbit/s"' \
    "$OUT/iperf3-$1-down.json" || true
}

run() {     # config name, netem arguments...
  local name=$1; shift
  echo "=== $name: ${*:-no emulation}"
  apply "$@"; measure "$name"
  [[ "$ONLY" == measure ]] && return 0
  NO_AUTOSTOP=1 bash scripts/setup_vm.sh run "$SERVER" "config/final-$name.yaml"
}

run w0
run w1 delay 2.5ms
run w2 delay 25ms
run w3 loss random 0.1%
run w4 loss random 1%
run w5 rate 1gbit
