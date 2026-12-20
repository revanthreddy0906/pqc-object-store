"""Pre-registered decisions for the journal-revision batches Q to Z and KMS (SoT v1.16 to v1.18).

Reads the per-run summaries (analysis/summarize.py), applies the rules written down before the
data existed and writes every number to one JSON file; azure_assets.py turns it into the paper's
tables, figures and macros. Nothing is pooled with the AWS batches.

    python analysis/azure_analysis.py --out results/azure

Rules: 'deficit' if the 90 % interval of a throughput ratio lies below 0.98, 'advantage' above
1.02; 'equivalent' by paired TOST at +-5 % (+-2 % also reported). Ratios are paired by repetition.
"""

from __future__ import annotations

import argparse
import io
import itertools
import json
import math
import re
import statistics
import sys
from collections import defaultdict
from datetime import datetime
from pathlib import Path

import zstandard

sys.path.insert(0, str(Path(__file__).resolve().parent))
import final_analysis as fa
import stats

RESULTS = Path("results")
NATIVE = Path("experiments/azure-x86/client0/native/20261219T213617Z")
KMS = Path("experiments/azure-x86/client0/kms/20261220T010101Z.jsonl")
FACTORS = ("calls", "alloc", "manifest")          # digits of F<calls><alloc><manifest>
CELLS8 = [f"F{c}{a}{m}" for c in (1, 4) for a in (0, 1) for m in (0, 1)]
TAILS = ("p95_ms", "p99_ms", "p999_ms")


# ---------------------------------------------------------------- statistics

def decide(logs: list[float]) -> dict:
    five, two = stats.paired_tost(logs), stats.paired_tost(logs, 0.98, 1.02)
    lo, hi = five.ci90
    # The rule is defined for throughput ratios only; for CPU and latency read the interval.
    verdict = "deficit" if hi < 0.98 else "advantage" if lo > 1.02 else "neither"
    return {"n": five.n, "ratio": five.ratio, "ci90": [lo, hi], "ci95": list(five.ci95),
            "rule": verdict, "p5": five.p, "p2": two.p, "eq5": five.p < 0.05, "eq2": two.p < 0.05,
            "sd_log": five.sd_log}


def t_test(values: list[float]) -> dict:
    """Two-sided one-sample t-test on log effects; the effect is returned as a ratio."""
    n, mean = len(values), statistics.fmean(values)
    se = statistics.stdev(values) / math.sqrt(n)
    half = stats.t_quantile(0.95, n - 1) * se
    return {"n": n, "ratio": math.exp(mean), "ci90": [math.exp(mean - half), math.exp(mean + half)],
            "p": 2 * (1 - stats.t_cdf(abs(mean / se), n - 1))}


def with_holm(family: dict[str, dict], key: str) -> None:
    for item, p in zip(family.values(), stats.holm([d[key] for d in family.values()])):
        item[key + "_holm"] = p


# ---------------------------------------------------------------- runs

class Runs:
    """Runs indexed by (experiment, operation, workers) -> mode -> repetition."""

    def __init__(self, *paths: Path) -> None:
        self.rows = [r for p in paths for r in fa.load_runs(p)]
        fa.flag_stalls(self.rows)
        self.cells: dict = defaultdict(lambda: defaultdict(dict))
        for r in self.rows:
            self.cells[r["experiment"], r["operation"], r["concurrency"]][r["mode"]][r["repetition"]] = r

    def ratio(self, cell: tuple, a: str, b: str, metric: str = "ops_per_s", clean: bool = False) -> dict:
        x, y = self.cells[cell][a], self.cells[cell][b]
        pairs = [(x[k], y[k]) for k in sorted(x) if k in y
                 and not (clean and (x[k]["stall"] or y[k]["stall"]))]
        return decide([math.log(p[metric] / q[metric]) for p, q in pairs])

    def compare(self, cell: tuple, a: str, b: str) -> dict:
        out = self.ratio(cell, a, b)
        out["nostall"] = self.ratio(cell, a, b, clean=True)
        out["cpu"] = self.ratio(cell, a, b, "cpu_ms_per_req")
        out["tails"] = {m: self.ratio(cell, a, b, m) for m in ("p50_ms", *TAILS)}
        return out

    def mean(self, cell: tuple, mode: str, metric: str) -> float:
        return statistics.fmean(r[metric] for r in self.cells[cell][mode].values())

    def describe(self, cell: tuple) -> dict:
        metrics = ("ops_per_s", "mean_ms", "p50_ms", "p99_ms", "cpu_ms_per_req", "ke_mean_ms",
                   "kdf_mean_ms", "aead_mean_ms", "s3_mean_ms", "client_host_cpu_pct", "server_cores",
                   "host_disk_write_mib_s", "host_disk_busy", "server_net_tx_mib_s")
        return {mode: {m: self.mean(cell, mode, m) for m in metrics}
                | {"stalls": sum(r["stall"] for r in runs.values()),
                   "failures": sum(r["failures"] for r in runs.values()), "n": len(runs)}
                for mode, runs in self.cells[cell].items()}


# ---------------------------------------------------------------- batches

def factorial(runs: Runs, cell: tuple) -> dict:
    """Main effects and interactions on log throughput, each computed within a repetition."""
    modes = runs.cells[cell]
    sign = {m: {"calls": 1 if m[1] == "4" else -1, "alloc": 1 if m[2] == "1" else -1,
                "manifest": 1 if m[3] == "1" else -1} for m in CELLS8}
    effects = {}
    for size in (1, 2, 3):
        for term in itertools.combinations(FACTORS, size):
            values = [sum(math.prod(sign[m][f] for f in term) * math.log(modes[m][rep]["ops_per_s"])
                          for m in CELLS8) / 4 for rep in sorted(modes["F100"])]
            effects["x".join(term)] = t_test(values)
    main = {k: v for k, v in effects.items() if "x" not in k}
    inter = {k: v for k, v in effects.items() if "x" in k}
    with_holm(main, "p")
    with_holm(inter, "p")
    against = {m: runs.compare(cell, m, "B2") for m in ["P1", *CELLS8]}
    if "C2" in modes:
        against["C2"] = runs.compare(cell, "C2", "B2")
    return {"main": main, "interactions": inter, "vs_B2": against,
            "python_layer": runs.compare(cell, "P1", "F410"), "cells": runs.describe(cell)}


def spread(runs: Runs, experiment: str) -> dict:
    cell = (experiment, "put", 1)
    mean = {m: runs.mean(cell, m, "aead_mean_ms") for m in runs.cells[cell]}
    return {"aead_ms": mean, "largest_to_smallest": max(mean.values()) / min(mean.values())}


def native(path: Path) -> dict:
    """Batches T and V: ratios per core count, and the two registered explanations of A2."""
    t: dict = defaultdict(lambda: defaultdict(dict))
    v: dict = defaultdict(dict)
    for line in (path / "t.jsonl").read_text().splitlines():
        r = json.loads(line)
        label = dict(x.split("=") for x in r["label"].split(","))
        t[int(label["cores"]), int(label["gogc"])][r["mode"]][int(label["rep"])] = r
    for line in (path / "v.jsonl").read_text().splitlines():
        r = json.loads(line)
        v[f"{r['lib']}:{r['mode']}"][int(r["label"].split("=")[1])] = r

    def compare(a: dict, b: dict) -> dict:
        def logs(metric):
            return [math.log(a[k][metric] / b[k][metric]) for k in sorted(a) if k in b]
        return {**decide(logs("ops_per_s")), "cpu": decide(logs("cpu_ms_per_req")),
                "tails": {m: decide(logs(m)) for m in TAILS}}

    def describe(x: dict) -> dict:
        return {m: statistics.fmean(r[m] for r in x.values()) for m in
                ("ops_per_s", "client_cores", "cpu_ms_per_req", "gc_cores", "gc_cycles",
                 "sched_wait_us_per_req", "sched_wait_mean_us", "alloc_bytes_per_req", "p99_ms")}

    out: dict = {"T": {}, "V": {}}
    for (cores, gogc), modes in sorted(t.items()):
        out["T"][f"{cores}:{gogc}"] = {
            "P1/B2": compare(modes["P1"], modes["B2"]), "P3/B2": compare(modes["P3"], modes["B2"]),
            "modes": {m: describe(x) for m, x in modes.items()}}
    # Registered explanations of A2. (a) runtime: a deficit goes with more scheduler waiting than
    # in cells without one. (b) garbage collection: at 16 cores the deficit becomes equivalent at
    # +-2 % with GOGC=800.
    def wait(cell):
        return statistics.fmean(m["sched_wait_us_per_req"] for m in cell["modes"].values())
    with_deficit = [wait(c) for c in out["T"].values() if c["P1/B2"]["rule"] == "deficit"]
    without = [wait(c) for c in out["T"].values() if c["P1/B2"]["rule"] != "deficit"]
    lazy = out["T"]["16:800"]["P1/B2"]
    out["A2"] = {"a_supported": bool(without) and min(with_deficit) > max(without),
                 "b_supported": out["T"]["16:100"]["P1/B2"]["rule"] == "deficit" and lazy["eq2"],
                 "wait_deficit_min": min(with_deficit), "wait_none_max": max(without),
                 "cells_without_deficit": len(without)}
    for a, b in (("std:P1", "std:B2"), ("std:P3", "std:B2"), ("circl:P1", "circl:B2"),
                 ("std:HP1", "std:HB2"), ("std:HP3", "std:HB2"), ("std:HB2", "std:B2"),
                 ("std:HP1", "std:P1"), ("std:HP3", "std:P3"), ("circl:P1", "std:P1"),
                 ("circl:B2", "std:B2")):
        out["V"][f"{a}/{b}"] = compare(v[a], v[b])
    out["V"]["modes"] = {m: describe(x) for m, x in v.items()}
    return out


def several_clients(paths: list[Path]) -> dict:
    """Batch Y: a run's throughput is the sum over client hosts; latency quantiles are averaged."""
    hosts = [Runs(p) for p in paths]
    out, family = {}, {}
    for cell in hosts[0].cells:
        total: dict = defaultdict(dict)
        for mode, reps in hosts[0].cells[cell].items():
            for rep in reps:
                same = [h.cells[cell][mode][rep] for h in hosts]
                total[mode][rep] = {"ops_per_s": sum(r["ops_per_s"] for r in same)} | {
                    m: statistics.fmean(r[m] for r in same) for m in (*TAILS, "cpu_ms_per_req")}
        name = f"{cell[1]}:{cell[2]}"
        out[name] = {}
        for a in ("P1", "P3"):
            def logs(metric, a=a, total=total):
                return [math.log(total[a][k][metric] / total["B2"][k][metric]) for k in sorted(total["B2"])]
            out[name][f"{a}/B2"] = {**decide(logs("ops_per_s")), "cpu": decide(logs("cpu_ms_per_req")),
                                    "tails": {m: decide(logs(m)) for m in TAILS}}
        family[name] = out[name]["P1/B2"]
        out[name]["total_ops"] = {m: statistics.fmean(r["ops_per_s"] for r in x.values())
                                  for m, x in total.items()}
        out[name]["hosts"] = [h.describe(cell) for h in hosts]
    with_holm(family, "p5")
    return out


def wire_bytes(folder: Path) -> dict:
    """Mean payload bytes received per 64 KiB GET, by mode (ciphertext and manifest)."""
    total, count = defaultdict(int), defaultdict(int)
    path = next(folder.glob("*/requests.jsonl.zst"))
    with path.open("rb") as raw:
        for i, line in enumerate(io.TextIOWrapper(zstandard.ZstdDecompressor().stream_reader(raw))):
            r = json.loads(line)
            if r["operation"] == "get" and r["phase"] != "warmup" and r["success"]:
                total[r["mode"]] += r["bytes_received"]
                count[r["mode"]] += 1
            if i > 400_000:
                break
    return {mode: total[mode] / count[mode] for mode in total}


def testbed() -> dict:
    """Network and disk baselines measured before the batches."""
    read = lambda p: json.loads(Path(p).read_text())
    out = {}
    for tag, folder in (("x86", "azure-x86"), ("arm", "azure-arm"), ("dist", "azure-dist")):
        base = Path("experiments") / folder
        links = [read(p)["end"]["sum_received"]["bits_per_second"] / 1e9
                 for p in base.glob("client0/baselines/iperf3-2*.json")]
        disks = [read(p)["jobs"][0] for p in base.glob("server*/baselines/fio-*.json")]
        out[tag] = {"gbit_s": statistics.fmean(links),
                    "read_mib_s": statistics.fmean(x["read"]["bw"] for x in disks) / 1024,
                    "write_mib_s": statistics.fmean(x["write"]["bw"] for x in disks) / 1024}
    out["http_rtt_ms"] = {w: read(f"experiments/azure-x86/client0/baselines/http-rtt-{w}.json")
                          ["http_rtt_ms"]["p50"] for w in ("w0", "w1", "w2", "w3", "w4", "w5")}
    return out


def server_load(folder: Path, summaries: Path) -> dict:
    """Batch Y: CPU and disk of all four nodes (sar, 5 s samples) inside the measured windows."""
    windows = defaultdict(list)
    for r in fa.load_runs(summaries):
        windows[f"{r['operation']}:{r['concurrency']}"].append((r["t0_ns"] / 1e9, r["t1_ns"] / 1e9))
    cpu, disk, sent = (defaultdict(list) for _ in range(3))
    for path in sorted(folder.glob("server*/node-stats/sar-*.txt")):
        lines = path.read_text().splitlines()
        day = re.search(r"\d{4}-\d\d-\d\d", lines[0]).group()
        for line in lines:
            f = line.split()
            if len(f) < 8 or f[1] not in ("all", "nvme1n1", "eth0"):
                continue
            end = datetime.fromisoformat(f"{day}T{f[0]}+00:00").timestamp()
            for cell, spans in windows.items():
                if any(a <= end - 5 and end <= b for a, b in spans):
                    if f[1] == "all":
                        cpu[cell].append(100 - float(f[7]))
                    elif f[1] == "nvme1n1":
                        disk[cell].append(float(f[9]))
                    else:
                        sent[cell].append(float(f[5]) * 1024 * 8 / 1e9)
    return {c: {"cpu_pct": statistics.fmean(cpu[c]), "disk_util_pct": statistics.fmean(disk[c]),
                "sent_gbit_s": statistics.fmean(sent[c]), "samples": len(cpu[c])} for c in windows}


def quantile(values: list[float], q: float) -> float:
    import numpy as np
    return float(np.quantile(values, q))


def kms(path: Path) -> dict:
    """Quantiles pooled over the ten repetitions, as registered (descriptive)."""
    times: dict = defaultdict(list)
    failures: dict = defaultdict(int)
    for line in path.read_text().splitlines():
        r = json.loads(line)
        if "operation" not in r:
            continue
        values = next(v for v in r.values() if isinstance(v, list))
        times[r["operation"]] += [x / 1e6 for x in values]
        failures[r["operation"]] += r.get("failures", 0)
    out = {op: {"n": len(v), "failures": failures[op], "p50": quantile(v, .5), "p95": quantile(v, .95),
                "p99": quantile(v, .99), "max": max(v)} for op, v in times.items()}
    out["remote_minus_local_p50"] = out["remote"]["p50"] - out["local"]["p50"]
    return out


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=RESULTS / "azure")
    args = parser.parse_args()
    x86 = Runs(*(RESULTS / f"azure-x86-{k}/runs.csv" for k in "abc"))
    arm = Runs(RESULTS / "azure-arm/runs.csv")
    out: dict = {}

    out["Q"] = {w: factorial(x86, ("final-q", "get", w)) for w in (500, 1)}
    out["R"] = factorial(arm, ("final-r", "get", 500))
    deficit, one_call = out["R"]["vs_B2"]["P1"], out["R"]["vs_B2"]["F100"]
    out["R"]["verdict"] = ("not replicated" if deficit["rule"] != "deficit" else
                           "binding explains the deficit" if one_call["eq2"] else "inconclusive")
    s = {"get:500": arm.compare(("final-s", "get", 500), "P1", "B2"),
         "put:128": arm.compare(("final-s", "put", 128), "P1", "B2")}
    with_holm(s, "p5")
    out["S"] = {**s, "cells": {k: arm.describe(("final-s", *c)) for k, c in
                               (("get:500", ("get", 500)), ("put:128", ("put", 128)))}}

    u = {}
    for op, w in (("get", 500), ("get", 1), ("put", 1)):
        cell = ("final-u", op, w)
        u[f"{op}:{w}"] = {f"{a}/{b}": x86.compare(cell, a, b) for a, b in
                          (("H1", "B2"), ("H1", "S2"), ("O1", "B2"), ("O1", "S2"), ("P1", "B2"),
                           ("S2", "B2"), ("K5", "P1"), ("K10", "P1"), ("K5", "B2"), ("K10", "B2"),
                           ("R3", "B2"), ("R3", "P1"), ("O1", "P1"), ("H1", "P1"),
                           # K5 and K10 make one foreign call, like H1: the fair comparison
                           ("K5", "H1"), ("K10", "H1"))}
        u[f"{op}:{w}"]["cells"] = x86.describe(cell)
    out["U"] = u

    out["W"] = {}
    for i in range(6):
        out["W"][f"w{i}"] = {f"{op}:{w}": {**x86.compare((f"final-w{i}", op, w), "P1", "B2"),
                                         "cells": x86.describe((f"final-w{i}", op, w))}
                             for op, w in (("get", 500), ("put", 128))}
    x1 = next(c for c in x86.cells if c[0] == "final-x1")
    out["X1"] = {m: x86.ratio(x1, "P1", "B2", m) for m in
                 ("sojourn_mean_ms", "sojourn_p99_ms", "cpu_ms_per_req", "ops_per_s")}
    out["X1"]["runs"] = {m: [{k: r[k] for k in ("repetition", "requests", "failures", "ops_per_s",
                                                 "sojourn_mean_ms", "sojourn_p99_ms", "drift",
                                                 "client_rss_window_drift_mib", "client_host_cpu_pct",
                                                 "slow_seconds")} for r in x.values()]
                         for m, x in x86.cells[x1].items()}
    x2 = ("final-x2", "get", 500)
    out["X2"] = {**x86.compare(x2, "P1", "B2"), "cells": x86.describe(x2)}
    out["Y"] = several_clients([RESULTS / f"azure-dist/client{i}/runs.csv" for i in (0, 1)])
    out["testbed"] = testbed()
    out["wire_bytes"] = wire_bytes(Path("experiments/azure-x86/client0/final-w5"))
    out["Yload"] = server_load(Path("experiments/azure-dist"), RESULTS / "azure-dist/client0/runs.csv")
    out["Z"], out["ZT"] = spread(x86, "final-z"), spread(x86, "final-zt")
    # ZT fixes the allocator's mmap threshold; Z keeps the default.
    out["Z"]["allocator_explanation_holds"] = (
        out["ZT"]["largest_to_smallest"] < 1.2 < out["Z"]["largest_to_smallest"])
    native_out = native(NATIVE)
    out["T"], out["V"], out["A2"] = native_out["T"], native_out["V"], native_out["A2"]
    out["KMS"] = kms(KMS)
    hosts = [Runs(RESULTS / f"azure-dist/client{i}/runs.csv") for i in (0, 1)]
    every = x86.rows + arm.rows + hosts[0].rows + hosts[1].rows
    native_rows = [json.loads(x) for f in ("t.jsonl", "v.jsonl")
                   for x in (NATIVE / f).read_text().splitlines()]
    out["totals"] = {"requests": sum(r["requests"] for r in every + native_rows),
                     "failures": sum(r["failures"] for r in every + native_rows),
                     "native_runs": len(native_rows), "runs": len(x86.rows) + len(arm.rows) + 90, "invalid": sum(
        not r["valid"] for r in x86.rows + arm.rows), "stalls": sum(r["stall"] for r in x86.rows + arm.rows)}
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "decisions.json").write_text(json.dumps(out, indent=1, default=float))
    print(f"wrote {args.out / 'decisions.json'}")


if __name__ == "__main__":
    main()
