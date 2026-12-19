#!/usr/bin/env bash
# Key vault for batch KMS (SoT v1.18), inside the benchmark's resource group. The private key is
# created in the vault and never leaves it. Run after `pqc-azure.sh up x86`.
#   kms.sh create    vault, RSA-3072 key, and permission for client0 to use the key
#   kms.sh run       run the measurement on client0 (nothing else may be running there)
set -euo pipefail
cd "$(dirname "$0")/../.."
source infra/azure/config.env
export AZURE_CORE_ONLY_SHOW_ERRORS=true
VAULT="pqc-$(az group show -n "$GROUP" --query id -o tsv | shasum | cut -c1-12)"; KEY_NAME=bench

role() {   # principal, type, role
  for _ in 1 2 3 4 5 6; do
    az role assignment create --assignee-object-id "$1" --assignee-principal-type "$2" --role "$3" \
      --scope "$(az keyvault show -n "$VAULT" --query id -o tsv)" -o none && return 0
    sleep 10
  done
  return 1
}

case "${1:-}" in
  create)
    az provider register --namespace Microsoft.KeyVault --wait
    az keyvault create -g "$GROUP" -n "$VAULT" -l "$LOCATION" --sku standard \
      --enable-rbac-authorization true --retention-days 7 -o none
    role "$(az ad signed-in-user show --query id -o tsv)" User "Key Vault Crypto Officer"
    role "$(az vm show -g "$GROUP" -n client0 --query identity.principalId -o tsv)" ServicePrincipal "Key Vault Crypto User"
    for _ in $(seq 12); do   # a new permission takes a few minutes to apply
      az keyvault key create --vault-name "$VAULT" -n "$KEY_NAME" --kty RSA --size 3072 \
        --ops wrapKey unwrapKey -o none 2>/dev/null && break
      sleep 20
    done
    az keyvault key show --vault-name "$VAULT" -n "$KEY_NAME" --query '{kty:key.kty,ops:key.keyOps}' -o json ;;
  run)
    ssh -i "$HOME/.ssh/pqc-azure" "ubuntu@$(az vm show -d -g "$GROUP" -n client0 --query publicIps -o tsv)" \
      "cd pqc && mkdir -p experiments/kms && .venv/bin/python scripts/kms_latency.py $VAULT $KEY_NAME experiments/kms/$(date -u +%Y%m%dT%H%M%SZ).jsonl" ;;
  *) sed -n '2,7p' "$0"; exit 1 ;;
esac
