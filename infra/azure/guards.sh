# Cost guards of pqc-azure.sh that do not depend on the machines themselves. Sourced, not run.

# One line per session: start, end (0 = not stopped by this script), USD per hour. A session that
# was not stopped here counts as MAX_HOURS long, so the total is an upper estimate.
LEDGER="$HERE/spend.tsv"           # git-ignored

spend() {
  touch "$LEDGER"
  awk -v m="$MAX_HOURS" '{h = $2 ? ($2-$1)/3600 : m; if (h > m) h = m; t += h*$3}
    END {printf "%.2f\n", t}' "$LEDGER"
}

close_session() {
  touch "$LEDGER"
  local lines; lines="$(awk -v now="$(date +%s)" -v OFS='\t' '{if ($2 == 0) $2 = now; print $1, $2, $3}' "$LEDGER")"
  [[ -z "$lines" ]] || printf '%s\n' "$lines" > "$LEDGER"
}

rate() {   # shape -> USD per hour
  awk -v k="$1" -v s="$PRICE_SERVER" -v x="$PRICE_X86" -v a="$PRICE_ARM" -v n="$PRICE_NODE" \
    -v e="$PRICE_EXTRAS" 'BEGIN{print (k == "dist" ? 4*n+2*x : k == "arm" ? s+a : s+x) + e}'
}

open_session() {   # shape; refuses when this session could pass the cap
  local per_hour so_far
  per_hour="$(rate "$1")"; so_far="$(spend)"
  awk -v n="$so_far" -v r="$per_hour" -v m="$MAX_HOURS" -v c="$SPEND_CAP" 'BEGIN{exit !(n + r*m <= c)}' \
    || die "spending cap: $so_far USD recorded; $MAX_HOURS h at $per_hour USD could pass $SPEND_CAP USD"
  printf '%s\t0\t%s\n' "$(date +%s)" "$per_hour" >> "$LEDGER"
  echo "Session at $per_hour USD per hour; $so_far of $SPEND_CAP USD recorded before it."
}

# Azure deallocates the machine at this time of day, even if the machine itself hangs.
auto_shutdown() {
  local at
  at="$(python3 -c "import datetime as d; print((d.datetime.now(d.timezone.utc) + d.timedelta(hours=$MAX_HOURS)).strftime('%H%M'))")"
  "${AZ[@]}" vm auto-shutdown -g "$GROUP" -n "$1" --time "$at" -o none
  echo "Azure will deallocate $1 at $at UTC"
}

# Budget e-mails to the account that is logged in. They warn; they do not stop anything.
cmd_budget() {
  local sub mail body
  sub="$("${AZ[@]}" account show --query id -o tsv)"
  mail="$("${AZ[@]}" account show --query user.name -o tsv)"
  body="$(python3 "$HERE/budget.py" "$BUDGET" "$mail")"
  "${AZ[@]}" rest --method put --body "$body" -o json \
    --url "https://management.azure.com/subscriptions/$sub/providers/Microsoft.Consumption/budgets/pqc-budget?api-version=2023-05-01" \
    --query 'properties.{amount:amount,spent:currentSpend,alerts:keys(notifications)}'
}
