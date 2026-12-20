#!/usr/bin/env bash
# Azure testbed for the journal revision (SoT v1.16). Run from anywhere on your laptop.
#
#   pqc-azure.sh check                 read-only: login, quota, prices (free)
#   pqc-azure.sh up x86|arm|dist       create machines (COSTS MONEY)
#                                        x86   1 server + 1 x86 client
#                                        arm   1 server + 1 ARM client
#                                        dist  4 storage nodes + 2 x86 clients
#   pqc-azure.sh provision             install everything on all machines
#   pqc-azure.sh baseline              network and disk baselines
#   pqc-azure.sh run CONFIG...         start experiments on the client(s), in tmux
#   pqc-azure.sh script FILE [ARG...]  start a repository script on client 0, in tmux
#   pqc-azure.sh logs | fetch | status | ssh NAME
#   pqc-azure.sh stop | start          stop DEALLOCATES (billing for compute ends)
#   pqc-azure.sh destroy               delete the resource group and everything in it
#
# Cost guards. On Azure a machine that shuts itself down is still billed until it is
# deallocated, so every machine has an identity that may manage machines in this resource
# group (and nothing outside it) and calls the Azure API to deallocate itself: when idle for 60 minutes, 10 minutes after the last
# experiment, and MAX_HOURS after each start. guards.sh adds limits that do not depend on the
# machines: Azure's own daily shutdown, a spending cap checked by `up` and `start`, budget e-mails.
#   pqc-azure.sh budget                create or update the budget e-mails (free)
#   pqc-azure.sh spend                 upper estimate of what this script has spent
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
REPO="$(cd "$HERE/../.." && pwd)"
source "$HERE/config.env"
STATE="$HERE/state.env"            # git-ignored
[[ "$GROUP" == pqc-bench ]] || STATE="$HERE/state-$GROUP.env"
KEY="$HOME/.ssh/pqc-azure"
SSH_OPTS=(-i "$KEY" -o StrictHostKeyChecking=accept-new -o ServerAliveInterval=30 -o ConnectTimeout=15)
export AZURE_CORE_ONLY_SHOW_ERRORS=true PYTHONWARNINGS=ignore
AZ=(az)

die() { echo "error: $*" >&2; exit 1; }
load_state() { [[ -f "$STATE" ]] || die "no testbed; run: $0 up x86|arm|dist"; source "$STATE"; }
source "$HERE/guards.sh"
machines() { echo "$SERVERS $CLIENTS"; }
public_ip() { "${AZ[@]}" vm show -d -g "$GROUP" -n "$1" --query publicIps -o tsv; }
private_ip() { "${AZ[@]}" vm show -d -g "$GROUP" -n "$1" --query privateIps -o tsv; }
remote() { local host=$1; shift; ssh "${SSH_OPTS[@]}" "ubuntu@$(public_ip "$host")" "$@"; }

cmd_check() {
  "${AZ[@]}" account show --query '{subscription:name,state:state}' -o table
  echo "Quota in $LOCATION (used / limit):"
  "${AZ[@]}" vm list-usage -l "$LOCATION" -o tsv --query '[].[localName,currentValue,limit]' \
    | grep -E '^Total Regional vCPUs|Standard Ddsv6 Family|Standard Dsv6 Family|DPSv5 Family' \
    | awk -F'\t' '{printf "  %-36s %s / %s\n", $1, $2, $3}'
  awk -v s="$PRICE_SERVER" -v x="$PRICE_X86" -v a="$PRICE_ARM" -v n="$PRICE_NODE" 'BEGIN{
    printf "Compute per hour: x86 $%.2f, arm $%.2f, dist $%.2f\n", s+x, s+a, 4*n+2*x}'
}

cmd_up() {
  local shape=${1:?x86, arm or dist}
  [[ -f "$STATE" ]] && die "a testbed already exists (status or destroy)"
  local servers clients server_size=$SERVER_SIZE client_size=$X86_SIZE arch=server
  case "$shape" in
    x86)  servers="server0"; clients="client0" ;;
    arm)  servers="server0"; clients="client0"; client_size=$ARM_SIZE; arch=server-arm64 ;;
    dist) servers="server0 server1 server2 server3"; clients="client0 client1"; server_size=$NODE_SIZE ;;
    *) die "unknown shape $shape" ;;
  esac
  local ip; ip="$(curl -fsS https://checkip.amazonaws.com | tr -d '[:space:]')"
  [[ "$ip" =~ ^[0-9.]+$ ]] || die "could not find this laptop's public IP"
  [[ -f "$KEY" ]] || ssh-keygen -q -t ed25519 -N '' -f "$KEY" -C pqc-azure
  open_session "$shape"
  printf 'SHAPE=%q\nSERVERS=%q\nCLIENTS=%q\n' "$shape" "$servers" "$clients" > "$STATE"

  "${AZ[@]}" group create -n "$GROUP" -l "$LOCATION" --tags project=pqc-bench -o none
  "${AZ[@]}" ppg create -g "$GROUP" -n pqc-ppg -l "$LOCATION" -t Standard -o none
  "${AZ[@]}" network nsg create -g "$GROUP" -n pqc-nsg -o none
  # Azure's default rules already admit traffic inside the virtual network and deny the rest.
  "${AZ[@]}" network nsg rule create -g "$GROUP" --nsg-name pqc-nsg -n ssh --priority 100 \
    --access Allow --protocol Tcp --direction Inbound --source-address-prefixes "$ip/32" \
    --destination-port-ranges 22 -o none
  "${AZ[@]}" network vnet create -g "$GROUP" -n pqc-net --address-prefix 10.9.0.0/16 \
    --subnet-name main --subnet-prefix 10.9.0.0/24 --network-security-group pqc-nsg -o none
  local name size image
  for name in $servers $clients; do
    size=$server_size; image="Canonical:ubuntu-24_04-lts:server:latest"
    if [[ "$name" == client* ]]; then size=$client_size; image="Canonical:ubuntu-24_04-lts:$arch:latest"; fi
    echo "creating $name ($size)"
    "${AZ[@]}" vm create -g "$GROUP" -n "$name" --image "$image" --size "$size" --zone "$ZONE" \
      --ppg pqc-ppg --vnet-name pqc-net --subnet main --nsg '' --accelerated-networking true \
      --public-ip-sku Standard --admin-username ubuntu --ssh-key-values "$KEY.pub" \
      --os-disk-size-gb "$([[ "$name" == client* ]] && echo "$CLIENT_DISK_GB" || echo 64)" \
      --storage-sku Premium_LRS --os-disk-delete-option Delete --nic-delete-option Delete \
      --assign-identity '[system]' -o none
    auto_shutdown "$name" || die "no Azure auto-shutdown for $name; run destroy"
  done
  local scope principal
  scope="$("${AZ[@]}" group show -n "$GROUP" --query id -o tsv)"
  for name in $servers $clients; do
    principal="$("${AZ[@]}" vm show -g "$GROUP" -n "$name" --query identity.principalId -o tsv)"
    local ok=0
    for _ in 1 2 3 4 5 6; do   # a new identity takes a moment to become visible
      "${AZ[@]}" role assignment create --assignee-object-id "$principal" --scope "$scope" \
        --assignee-principal-type ServicePrincipal --role "Virtual Machine Contributor" -o none && { ok=1; break; }
      sleep 10
    done
    (( ok )) || die "no deallocate permission for $name; run destroy, or it will not stop itself"
  done
  cmd_status
  echo "Next: $0 provision"
}

cmd_status() {
  load_state
  "${AZ[@]}" vm list -d -g "$GROUP" -o table \
    --query '[].{Name:name,Size:hardwareProfile.vmSize,State:powerState,PublicIP:publicIps,PrivateIP:privateIps}'
  echo "Only 'VM deallocated' stops compute billing; 'VM stopped' does not."
}

bundle() {
  [[ -z "$(git -C "$REPO" status --porcelain --untracked-files=no)" ]] \
    || die "commit first: only committed code is deployed"
  local out; out="$(mktemp -d)/pqc.tar.gz"
  git -C "$REPO" archive --format=tar.gz -o "$out" HEAD; echo "$out"
}

push_code() {   # bundle, machine, keep existing files?
  scp "${SSH_OPTS[@]}" "$1" "ubuntu@$(public_ip "$2"):pqc.tar.gz" >/dev/null
  remote "$2" "mkdir -p pqc && tar -xzf pqc.tar.gz -C pqc && rm pqc.tar.gz && echo $(git -C "$REPO" rev-parse HEAD) > pqc/GIT_COMMIT"
}

cmd_provision() {
  load_state
  local file password name volumes="" nodes="" first="" pids=()
  file="$(bundle)"; password="$(openssl rand -hex 24)"   # lives only on the machines
  for name in $SERVERS; do
    local ip; ip="$(private_ip "$name")"
    [[ -z "$first" ]] && first=$ip
    volumes+=" http://$name:9000/data/pqc"; nodes+="${nodes:+,}$ip:9000"
  done
  [[ "$SHAPE" == dist ]] || { volumes=""; nodes=""; }
  for name in $(machines); do push_code "$file" "$name"; done
  # All storage nodes must be up before a distributed store becomes healthy: start them together.
  for name in $SERVERS; do
    remote "$name" "cd pqc && CLOUD=azure MAX_HOURS=$MAX_HOURS MINIO_VOLUMES_LIST='$volumes' MINIO_ROOT_PASSWORD=$password bash scripts/setup_vm.sh server" &
    pids+=($!)
  done
  for pid in "${pids[@]}"; do wait "$pid" || die "a server failed to set up"; done
  for name in $CLIENTS; do
    remote "$name" "cd pqc && CLOUD=azure MAX_HOURS=$MAX_HOURS MINIO_NODES=$nodes MINIO_ROOT_PASSWORD=$password SERVER_IP=$first bash scripts/setup_vm.sh client"
  done
  echo "Provisioned ($SHAPE). Next: $0 baseline"
}

cmd_update() { load_state; local file name; file="$(bundle)"; for name in $(machines); do push_code "$file" "$name"; done; }

cmd_baseline() {
  load_state
  local name server
  for server in $SERVERS; do remote "$server" "cd pqc && bash scripts/setup_vm.sh fio"; done
  for name in $CLIENTS; do for server in $SERVERS; do
    remote "$name" "cd pqc && bash scripts/setup_vm.sh baseline $(private_ip "$server")"
  done; done
}

in_tmux() { remote "$1" "cd pqc && mkdir -p experiments && tmux new-session -d -s bench \"$2 2>&1 | tee -a experiments/bench.log\""; }

cmd_run() {
  load_state; (( $# )) || die "usage: $0 run config/..."
  local c name i=0 server token count; server="$(private_ip server0)"
  for c in "$@"; do [[ -f "$REPO/$c" ]] || die "no such config: $c"; done
  token="$(date -u +%Y%m%dT%H%M%SZ)"; count=$(wc -w <<<"$CLIENTS" | tr -d ' ')
  for name in $CLIENTS; do
    in_tmux "$name" "PQC_PEERS=$count PQC_PEER_ID=$i PQC_PEER_TOKEN=$token bash scripts/setup_vm.sh run $server $*"
    i=$((i + 1))
  done
  echo "Started on $count client(s): $*"
}

cmd_script() { load_state; [[ -f "$REPO/${1:?script}" ]] || die "no such file: $1"; in_tmux client0 "{ bash $* ; bash scripts/setup_vm.sh finish ; }"; }

cmd_logs() { load_state; remote client0 "tail -n 40 -f pqc/experiments/bench.log"; }

cmd_fetch() {
  load_state
  local name dest
  for name in $(machines); do
    dest="$REPO/experiments/azure-$SHAPE/$name"; mkdir -p "$dest"
    rsync -az --partial -e "ssh ${SSH_OPTS[*]}" "ubuntu@$(public_ip "$name"):pqc/experiments/" "$dest/" \
      || echo "warning: $name not fetched (stopped?)"
  done
}

cmd_stop() {   # waits, so "stopped" is reported only when Azure confirms it
  load_state
  local n pid pids=()
  for n in $(machines); do "${AZ[@]}" vm deallocate -g "$GROUP" -n "$n" & pids+=($!); done
  for pid in "${pids[@]}"; do wait "$pid" || die "a machine was not deallocated; see: $0 status"; done
  close_session; cmd_status
}

cmd_start() {
  load_state; close_session; open_session "$SHAPE"
  local n
  for n in $(machines); do auto_shutdown "$n"; "${AZ[@]}" vm start -g "$GROUP" -n "$n"; done
  cmd_status
}

cmd_destroy() {
  echo "This deletes resource group '$GROUP' and everything in it. Run '$0 fetch' first."
  read -r -p "Type 'destroy' to continue: " answer; [[ "$answer" == destroy ]] || die "cancelled"
  "${AZ[@]}" group delete -n "$GROUP" --yes
  close_session
  rm -f "$STATE"; echo "Resource group deleted: nothing is billed any more."
}

main() {
  case "${1:-}" in
    check) cmd_check ;; up) shift; cmd_up "$@" ;; provision) cmd_provision ;; update) cmd_update ;;
    baseline) cmd_baseline ;; run) shift; cmd_run "$@" ;; script) shift; cmd_script "$@" ;;
    logs) cmd_logs ;; fetch) cmd_fetch ;; status) cmd_status ;;
    ssh) load_state; ssh "${SSH_OPTS[@]}" "ubuntu@$(public_ip "${2:-client0}")" ;;
    budget) cmd_budget ;; spend) echo "$(spend) of $SPEND_CAP USD (upper estimate)" ;;
    stop) cmd_stop ;; start) cmd_start ;; destroy) cmd_destroy ;;
    *) sed -n '2,24p' "$0"; exit 1 ;;
  esac
}
main "$@"; exit $?
