"""Tables and numbers for the journal revision (SoT v1.16). Batches are added as they finish.

  tails   p95, p99 and p99.9 latency ratios ML-KEM-768/X25519 in the primary cells (exploratory:
          computed before v1.16 was registered)

    python analysis/journal_assets.py --out paper/generated
"""

from __future__ import annotations

import argparse
import csv
import math
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import stats
from make_paper_assets import Macros
from revision_assets import tex_table

TAILS = ("p95_ms", "p99_ms", "p999_ms")
CELLS = [("get", 65536, 128), ("get", 65536, 500), ("put", 65536, 32), ("put", 65536, 128),
         ("put", 2**20, 32), ("get", 2**20, 32), ("put", 2**24, 32), ("get", 2**24, 32)]
PRIMARY = {"Xeight": ("results/revision/runs.csv", {"final-e", "final-ek"}),
           "Arm": ("results/revision-arm/runs.csv", {"final-i", "final-ik"})}


def size_label(size: int) -> str:
    return f"{size // 1024}\\,KiB" if size < 2**20 else f"{size // 2**20}\\,MiB"


def load(path: str, experiments: set[str]) -> dict:
    """(operation, size, workers) -> mode -> repetition -> run."""
    cells: dict = defaultdict(lambda: defaultdict(dict))
    with open(path, encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            if row["experiment"] in experiments and row["loop"] == "closed":
                key = (row["operation"], int(row["size"]), int(row["concurrency"]))
                # The knee cell exists in E and EK/IK; only the 20-repetition batch is primary.
                repetition = (row["experiment"], int(row["repetition"]))
                cells[key][row["mode"]][repetition] = row
    return cells


def ratio(modes: dict, a: str, b: str, metric: str) -> stats.Tost:
    logs = [math.log(float(modes[a][r][metric]) / float(modes[b][r][metric]))
            for r in sorted(modes[a]) if r in modes[b]]
    return stats.paired_tost(logs, 0.95, 1.05)


def tails(out: Path, macros: Macros) -> None:
    rows = []
    results: dict = {}
    for platform, (path, experiments) in PRIMARY.items():
        cells = load(path, experiments)
        for key in CELLS:
            modes = cells[key]
            for metric in TAILS:
                results[platform, key, metric] = ratio(modes, "P1", "B2", metric)
    for key in CELLS:
        operation, size, workers = key
        row = [f"{size_label(size)} {operation.upper()}, {workers}"]
        for platform in PRIMARY:
            for metric in TAILS:
                r = results[platform, key, metric]
                row.append(f"{r.ratio:.3f} [{r.ci90[0]:.3f}, {r.ci90[1]:.3f}]")
        rows.append(row)
    head = ["p95", "p99", "p99.9"]
    tex_table(out / "tab-tails.tex", ["Cell (size, op., workers)", *head, *head], rows, "lccc|ccc",
              " & \\multicolumn{3}{c|}{x86 client (\\lab{Primary-x86})} & "
              "\\multicolumn{3}{c}{ARM client (\\lab{Primary-ARM})}")
    hot = [results[p, ("get", 65536, 500), m] for p in PRIMARY for m in TAILS]
    macros.add("JrTailHotLo", f"{min(r.ratio for r in hot):.3f}")
    macros.add("JrTailHotHi", f"{max(r.ratio for r in hot):.3f}")
    worst = results["Arm", ("get", 2**20, 32), "p999_ms"]
    macros.add("JrTailWorst", f"{worst.ratio:.2f}")
    macros.add("JrTailWorstCI", f"[{worst.ci90[0]:.2f}, {worst.ci90[1]:.2f}]")
    above = [k for k, r in results.items() if r.ci90[0] > 1]
    below = [k for k, r in results.items() if r.ci90[1] < 1]
    macros.add("JrTailTotal", str(len(results)))
    macros.add("JrTailAbove", str(len(above)))
    macros.add("JrTailBelow", str(len(below)))
    for platform, key, metric in above:
        r = results[platform, key, metric]
        print(f"  ML-KEM tail higher: {platform} {key} {metric} {r.ratio:.3f} {r.ci90}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=Path("paper/generated"))
    args = parser.parse_args()
    macros = Macros()
    tails(args.out, macros)
    macros.write(args.out / "journal.tex")
    print(f"wrote {len(macros.lines)} macros")


if __name__ == "__main__":
    main()
