#!/usr/bin/env bash
# Batches T and V (SoT v1.16): the native reader, 64 KiB GET, randomized complete blocks.
#   T  1, 2, 4, 8 and 16 cores with 128 workers, and 16 cores with a lazier garbage collector
#   V  one core, 128 workers: standard library, CIRCL and standard HPKE
# One JSON line per run. A separate pass records CPU profiles and supplies no results.
#   native_revision.sh [REPETITIONS]
set -euo pipefail
cd "$(dirname "$0")/.."
REPS=${1:-10}; GO_VERSION=1.26.2
OUT="experiments/native/$(date -u +%Y%m%dT%H%M%SZ)"; mkdir -p "$OUT"
export OQS_INSTALL_PATH="$PWD/.local/liboqs"
set -a; source .env; set +a

ARCH="$(dpkg --print-architecture)"
if [[ ! -x .local/go/bin/go ]]; then
  file="go$GO_VERSION.linux-$ARCH.tar.gz"; mkdir -p .local
  curl -fsSL "https://go.dev/dl/$file" -o ".local/$file"
  want="$(curl -fsSL 'https://go.dev/dl/?mode=json&include=all' | jq -r --arg f "$file" '.[].files[] | select(.filename==$f) | .sha256')"
  echo "$want  .local/$file" | sha256sum -c -
  tar -C .local -xzf ".local/$file"
fi
BIN="$PWD/.local/pqcnative"
(cd native && CGO_ENABLED=0 GOTOOLCHAIN=local ../.local/go/bin/go test ./... \
  && CGO_ENABLED=0 GOTOOLCHAIN=local ../.local/go/bin/go build -trimpath -o "$BIN" .)
FIX="$PWD/.local/native-fixture.json"
.venv/bin/python scripts/native_fixture.py --objects "$FIX" --count 32 --size 65536
"$BIN" -fixture "$FIX" -prepare-hpke 32

pick() { shuf --random-source=<(openssl enc -aes-256-ctr -pass "pass:$1" -nosalt </dev/zero 2>/dev/null); }

one() {   # output file, label, cores, GOGC, library, mode, extra arguments...
  local file=$1 label=$2 cores=$3 gogc=$4 lib=$5 mode=$6; shift 6
  local last=$((cores - 1))
  # Cores are pinned in ascending order; on x86 two neighbouring numbers share a physical core.
  GOMAXPROCS=$cores GOGC=$gogc taskset -c "0-$last" "$BIN" -fixture "$FIX" -mode "$mode" \
    -lib "$lib" -workers 128 -label "$label" "$@" >> "$file"
  tail -1 "$file" | jq -r '"\(.label) \(.lib) \(.mode): \(.ops_per_s|floor) req/s, \(.client_cores*100|floor/100) cores, \(.failures) failed"'
  sleep 5
}

for rep in $(seq "$REPS"); do
  for cell in $(printf '%s\n' 1:100 2:100 4:100 8:100 16:100 16:800 | pick "20261270-$rep"); do
    for mode in $(printf 'B2\nP1\nP3\n' | pick "20261270-$rep-$cell"); do
      one "$OUT/t.jsonl" "rep=$rep,cores=${cell%%:*},gogc=${cell##*:}" "${cell%%:*}" "${cell##*:}" std "$mode"
    done
  done
  for item in $(printf '%s\n' std:B2 std:P1 std:P3 circl:B2 circl:P1 std:HB2 std:HP1 std:HP3 | pick "20261271-$rep"); do
    one "$OUT/v.jsonl" "rep=$rep" 1 100 "${item%%:*}" "${item##*:}"
  done
done
for mode in B2 P1 P3; do for cores in 1 16; do
  one "$OUT/profiled.jsonl" "profile,cores=$cores" "$cores" 100 std "$mode" -cpuprofile "$OUT/$mode-$cores.pprof"
  .local/go/bin/go tool pprof -top -nodecount=60 "$BIN" "$OUT/$mode-$cores.pprof" > "$OUT/$mode-$cores.txt" 2>/dev/null
done; done
lscpu > "$OUT/lscpu.txt"; lscpu -e > "$OUT/topology.txt"
(cd "$OUT" && sha256sum * > checksums.sha256)
echo "wrote $OUT"
