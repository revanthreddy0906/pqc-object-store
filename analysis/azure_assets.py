"""Tables, figures and LaTeX macros of the journal-revision batches (SoT v1.16 to v1.18).

Everything is read from results/azure/decisions.json, which azure_analysis.py writes by applying
the registered rules; nothing is tested or re-decided here.

    python analysis/azure_assets.py --out paper/generated
"""

from __future__ import annotations

import argparse
import json
import math
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from make_paper_assets import COLOR, INK, INK2, Macros, components_table, num, plt
from revision_assets import COLOR as REV_COLOR
from revision_assets import tex_table

DECISIONS = Path("results/azure/decisions.json")
VERDICT = {"deficit": "deficit", "advantage": "advantage", "neither": "neither"}
FACTOR = {"calls": "four foreign calls instead of one",
          "alloc": "a key-encapsulation object per operation",
          "manifest": "1{,}056 more manifest bytes"}
LIBRARIES = [("H1", "ML-KEM-768", "liboqs, one call"), ("O1", "ML-KEM-768", "OpenSSL"),
             ("P1", "ML-KEM-768", "liboqs, binding"), ("K5", "ML-KEM-512", "liboqs, one call"),
             ("K10", "ML-KEM-1024", "liboqs, one call"), ("S2", "X25519", "libsodium"),
             ("R3", "RSA-3072", "OpenSSL")]
NETWORK = [("w0", "Zero", "none"), ("w1", "Five", "+5\\,ms round trip"),
           ("w2", "Fifty", "+50\\,ms round trip"), ("w3", "LossLow", "0.1\\,\\% loss"),
           ("w4", "LossHigh", "1\\,\\% loss"), ("w5", "Gbit", "1\\,Gbit/s")]
SETTINGS = [("1:100", "One"), ("2:100", "Two"), ("4:100", "Four"), ("8:100", "Eight"),
            ("16:100", "Sixteen"), ("16:800", "Lazy")]


def r3(x: float) -> str:
    return f"{x:.3f}"


def interval(c: dict) -> str:
    lo, hi = c["ci90"]
    return f"[{lo:.3f}, {hi:.3f}]"


def both(c: dict) -> str:
    return f"{c['ratio']:.3f} {interval(c)}"


def margins(c: dict) -> str:
    """Tightest margin at which the cell is equivalent (unadjusted)."""
    return "$\\pm$2\\,\\%" if c["eq2"] else "$\\pm$5\\,\\%" if c["eq5"] else "--"


def add(m: Macros, name: str, c: dict) -> None:
    """Ratio, its 90 % interval, and the loss in percent."""
    m.add(name, r3(c["ratio"]))
    m.add(f"{name}CI", "{:.3f}--{:.3f}".format(*c["ci90"]))
    m.add(f"{name}Loss", f"{abs(1 - c['ratio']) * 100:.1f}")


def macro_numbers(d: dict, m: Macros) -> None:
    # Q and R: the factorial
    for tag, f in (("AzQ", d["Q"]["500"]), ("AzR", d["R"])):
        for factor in FACTOR:
            c = f["main"][factor]
            add(m, f"{tag}Main{factor.capitalize()}", c)
            p = c["p_holm"]
            m.add(f"{tag}Main{factor.capitalize()}P", f"{p:.3f}" if p >= 0.001 else "<0.001")
        m.add(f"{tag}InteractionP", f"{min(c['p_holm'] for c in f['interactions'].values()):.2f}")
        add(m, f"{tag}Python", f["python_layer"])
        add(m, f"{tag}Binding", f["vs_B2"]["P1"])
        add(m, f"{tag}OneCall", f["vs_B2"]["F100"])
        m.add(f"{tag}BindingCpu", r3(f["vs_B2"]["P1"]["cpu"]["ratio"]))
        hosts = [c["client_host_cpu_pct"] for c in f["cells"].values()]
        m.add(f"{tag}HostLo", num(min(hosts)))
        m.add(f"{tag}HostHi", num(max(hosts)))
    m.add("AzRVerdict", d["R"]["verdict"])
    add(m, "AzRPadded", d["R"]["vs_B2"]["C2"])
    m.add("AzRImplied", r3(1 / d["R"]["vs_B2"]["P1"]["cpu"]["ratio"]))
    q1 = d["Q"]["1"]
    add(m, "AzQOneBinding", q1["vs_B2"]["P1"])
    m.add("AzQOneMinP", f"{min(c['p_holm'] for c in q1['main'].values()):.2f}")

    # S: ARM with 50 repetitions
    for cell, tag in (("get:500", "AzSGet"), ("put:128", "AzSPut")):
        c = d["S"][cell]
        add(m, tag, c)
        p = c["p5_holm"]
        m.add(f"{tag}P", f"{p:.4f}" if p >= 0.0001 else "<0.0001")
    for k, t in (("p95_ms", "PninetyFive"), ("p999_ms", "PthreeNines")):
        m.add(f"AzSGet{t}", r3(d["S"]["get:500"]["tails"][k]["ratio"]))

    # U: libraries and parameter sets
    u = d["U"]["get:500"]
    for key, tag in (("H1/B2", "DirectEcdh"), ("H1/S2", "DirectSodium"), ("O1/B2", "OpensslEcdh"),
                     ("O1/S2", "OpensslSodium"), ("P1/B2", "BindingEcdh"), ("S2/B2", "SodiumEcdh"),
                     ("K5/B2", "FiveEcdh"), ("K10/B2", "TenEcdh"), ("K5/H1", "FiveDirect"),
                     ("K10/H1", "TenDirect"), ("R3/B2", "RsaEcdh")):
        add(m, f"AzU{tag}", u[key])
    pairs = [u[k]["ratio"] for k in ("H1/B2", "H1/S2", "O1/B2", "O1/S2")]
    m.add("AzUPairLo", r3(min(pairs)))
    m.add("AzUPairHi", r3(max(pairs)))
    add(m, "AzURsaOne", d["U"]["get:1"]["R3/B2"])
    one = d["U"]["get:1"]["cells"]
    for mode, tag in (("B2", "Ecdh"), ("H1", "Direct"), ("P1", "Binding"), ("O1", "Openssl"),
                      ("S2", "Sodium"), ("K5", "Five"), ("K10", "Ten"), ("R3", "Rsa")):
        m.add(f"AzKe{tag}", f"{one[mode]['ke_mean_ms']:.3f}")
        m.add(f"AzKdf{tag}", f"{one[mode]['kdf_mean_ms'] * 1000:.1f}")
    same = [one[x]["kdf_mean_ms"] * 1000 for x in ("B2", "O1", "R3")]
    other = [one[x]["kdf_mean_ms"] * 1000 for x in ("S2", "H1", "P1", "K5", "K10")]
    for tag, values in (("Same", same), ("Other", other)):
        m.add(f"AzKdf{tag}Lo", f"{min(values):.1f}")
        m.add(f"AzKdf{tag}Hi", f"{max(values):.1f}")

    # T and V: the native reader
    for key, tag in SETTINGS:
        t = d["T"][key]
        add(m, f"AzT{tag}Mlkem", t["P1/B2"])
        add(m, f"AzT{tag}Xwing", t["P3/B2"])
        m.add(f"AzT{tag}Cores", f"{t['modes']['B2']['client_cores']:.1f}")
        m.add(f"AzT{tag}Cpu", r3(t["P1/B2"]["cpu"]["ratio"]))
        m.add(f"AzT{tag}Wait", num(t["modes"]["P1"]["sched_wait_us_per_req"]))
    used = [x["client_cores"] for x in d["T"]["16:800"]["modes"].values()]
    m.add("AzTLazyCoresLo", f"{min(used):.1f}")
    m.add("AzTLazyCoresHi", f"{max(used):.1f}")
    gain = [d["T"][k]["modes"]["B2"]["ops_per_s"] for k in ("16:800", "16:100")]
    m.add("AzTLazyGain", num((gain[0] / gain[1] - 1) * 100))
    registered = [d["T"][k]["P1/B2"] for k, _ in SETTINGS[:-1]]
    m.add("AzTLossLo", f"{min(1 - c['ratio'] for c in registered) * 100:.1f}")
    m.add("AzTLossHi", f"{max(1 - c['ratio'] for c in registered) * 100:.1f}")
    m.add("AzTWaitDeficit", num(d["A2"]["wait_deficit_min"]))
    m.add("AzTWaitNone", num(d["A2"]["wait_none_max"]))
    for key, tag in (("std:P1/std:B2", "Std"), ("std:P3/std:B2", "StdXwing"),
                     ("circl:P1/circl:B2", "Circl"), ("std:HP1/std:HB2", "Hpke"),
                     ("std:HP3/std:HB2", "HpkeXwing"), ("std:HB2/std:B2", "HpkeEcdh"),
                     ("std:HP1/std:P1", "HpkeOwn"), ("std:HP3/std:P3", "HpkeOwnXwing"),
                     ("circl:P1/std:P1", "CirclStd"), ("circl:B2/std:B2", "CirclStdEcdh")):
        add(m, f"AzV{tag}", d["V"][key])

    # W: network
    for key, tag, _ in NETWORK:
        add(m, f"AzW{tag}Get", d["W"][key]["get:500"])
        add(m, f"AzW{tag}Put", d["W"][key]["put:128"])
    for key, tag in (("w2", "Fifty"), ("w5", "Gbit")):
        m.add(f"AzW{tag}Cpu", num(d["W"][key]["get:500"]["cells"]["B2"]["client_host_cpu_pct"]))

    wire = d["wire_bytes"]
    m.add("AzWireEcdh", num(wire["B2"]))
    m.add("AzWireMlkem", num(wire["P1"]))
    m.add("AzWireRatio", r3(wire["B2"] / wire["P1"]))

    # Testbeds
    t = d["testbed"]
    for tag, name in (("x86", "Xeight"), ("arm", "Arm"), ("dist", "Dist")):
        m.add(f"AzLink{name}", f"{t[tag]['gbit_s']:.1f}")
        m.add(f"AzDiskRead{name}", num(t[tag]["read_mib_s"], -1))
        m.add(f"AzDiskWrite{name}", num(t[tag]["write_mib_s"], -1))
    for key, tag, _ in NETWORK:
        m.add(f"AzRtt{tag}", f"{t['http_rtt_ms'][key]:.{2 if key in ('w0', 'w3', 'w4', 'w5') else 1}f}")

    # X: longer runs with the garbage collector on
    x = d["X1"]
    add(m, "AzXMean", x["sojourn_mean_ms"])
    add(m, "AzXTail", x["sojourn_p99_ms"])
    add(m, "AzXCpu", x["cpu_ms_per_req"])
    m.add("AzXDrift", f"{max(abs(r['drift']) for v in x['runs'].values() for r in v) * 100:.1f}")
    m.add("AzXRequests", f"{sum(r['requests'] for v in x['runs'].values() for r in v) / 1e6:.1f}")
    add(m, "AzXHot", d["X2"])

    # Y: four nodes, two clients
    for cell, tag in (("get:128", "AzYGetMid"), ("get:500", "AzYGetHot"), ("put:128", "AzYPut")):
        y = d["Y"][cell]
        add(m, tag, y["P1/B2"])
        add(m, f"{tag}Xwing", y["P3/B2"])
        m.add(f"{tag}Ops", num(y["total_ops"]["B2"], -1))
        m.add(f"{tag}Server", num(d["Yload"][cell]["cpu_pct"]))
        m.add(f"{tag}Client", num(statistics.fmean(h["B2"]["client_host_cpu_pct"]
                                                   for h in y["hosts"])))
    m.add("AzYMaxP", f"{max(d['Y'][c]['P1/B2']['p5_holm'] for c in d['Y']):.3f}")

    # Z: allocator diagnostic repeated
    for key, tag in (("Z", "Default"), ("ZT", "Fixed")):
        values = d[key]["aead_ms"].values()
        m.add(f"AzZ{tag}Lo", f"{min(values):.2f}")
        m.add(f"AzZ{tag}Hi", f"{max(values):.2f}")
        m.add(f"AzZ{tag}Spread", f"{d[key]['largest_to_smallest']:.1f}")

    # Remote key service
    k = d["KMS"]
    for who, tag in (("local", "Local"), ("remote", "Remote"), ("api", "Api")):
        m.add(f"AzKms{tag}Median", f"{k[who]['p50']:.{2 if who == 'local' else 1}f}")
        m.add(f"AzKms{tag}Tail", f"{k[who]['p99']:.{2 if who == 'local' else 0}f}")
    m.add("AzKmsTimes", num(k["remote"]["p50"] / k["local"]["p50"]))
    m.add("AzKmsOverMlkem", num(k["remote"]["p50"] / one["H1"]["ke_mean_ms"], -2))
    m.add("AzKmsN", num(k["remote"]["n"]))

    # Size of the campaign
    t = d["totals"]
    m.add("AzRuns", num(t["runs"]))
    m.add("AzNativeRuns", num(t["native_runs"]))
    m.add("AzRequests", f"{t['requests'] / 1e6:.1f}")
    # All pre-registered experiments: confirmatory campaign, follow-ups (Python and native), Azure.
    earlier = earlier_macros()
    registered = sum(float(earlier[k]) for k in ("RevAllRequests", "AudRequests", "AudNRequests"))
    m.add("AzTotalRequests", num(math.floor(registered + t["requests"] / 1e6)))
    m.add("AzFailures", num(t["failures"]))
    m.add("AzStalls", num(t["stalls"]))


def tables(d: dict, out: Path) -> None:
    q, r = d["Q"]["500"], d["R"]
    rows = []
    for factor, text in FACTOR.items():
        a, b = q["main"][factor], r["main"][factor]
        pv = lambda c: "$<$0.001" if c["p_holm"] < 0.001 else f"{c['p_holm']:.3f}"
        rows.append([f"Effect of {text}", both(a), pv(a), both(b), pv(b)])
    names = [("F100", "One call, no object / X25519"), ("F410", "Four calls, object / X25519"),
             ("P1", "Binding (P1) / X25519")]
    for mode, text in names:
        rows.append([text, both(q["vs_B2"][mode]), "", both(r["vs_B2"][mode]), ""])
    rows.append(["Binding / four calls, object", both(q["python_layer"]), "",
                 both(r["python_layer"]), ""])
    rows.append(["X25519, padded manifest / X25519", "--", "", both(r["vs_B2"]["C2"]), ""])
    tex_table(out / "tab-factorial.tex",
              ["Comparison", "Ratio", "$p_{\\mathrm{Holm}}$", "Ratio", "$p_{\\mathrm{Holm}}$"],
              rows, "lcccc", " & \\multicolumn{2}{c}{x86 client (\\lab{Factorial-x86})} & "
              "\\multicolumn{2}{c}{ARM client (\\lab{Factorial-ARM})}")

    u, one, put = (d["U"][k] for k in ("get:500", "get:1", "put:1"))
    rows = [["B2", "X25519", "OpenSSL", f"{put['cells']['B2']['ke_mean_ms']:.3f}",
             f"{one['cells']['B2']['ke_mean_ms']:.3f}", "1", "1", "--"]]
    for mode, algorithm, library in LIBRARIES:
        c = u[f"{mode}/B2"]
        rows.append([mode, algorithm, library, f"{put['cells'][mode]['ke_mean_ms']:.3f}",
                     f"{one['cells'][mode]['ke_mean_ms']:.3f}", both(c), r3(c["cpu"]["ratio"]),
                     margins(c)])
    tex_table(out / "tab-libraries.tex",
              ["Mode", "Algorithm", "Library", "PUT (ms)", "GET (ms)", "Throughput / X25519",
               "CPU / X25519", "Equivalent at"], rows, "lllrrccc",
              " & & & \\multicolumn{2}{c}{Key establishment, 1 worker} & "
              "\\multicolumn{3}{c}{64\\,KiB GET, 500 workers}")

    rows = []
    for key, _ in SETTINGS:
        cores, gogc = key.split(":")
        t = d["T"][key]
        b = t["modes"]["B2"]
        rows.append([cores, gogc, num(b["ops_per_s"], -1), f"{b['client_cores']:.1f}",
                     num(t["modes"]["P1"]["sched_wait_us_per_req"]), both(t["P1/B2"]),
                     both(t["P3/B2"])])
    tex_table(out / "tab-cores.tex",
              ["Cores", "GOGC", "X25519 req/s", "Cores used", "Wait (\\textmu s)",
               "ML-KEM-768 / X25519", "X-Wing / X25519"], rows, "rrrrrcc")

    v = d["V"]
    rows = []
    for a, b, text in (
            ("std:P1", "std:B2", "Standard library: ML-KEM-768 / X25519"),
            ("std:P3", "std:B2", "Standard library: X-Wing / X25519"),
            ("circl:P1", "circl:B2", "CIRCL: ML-KEM-768 / X25519"),
            ("std:HP1", "std:HB2", "HPKE: ML-KEM-768 / X25519"),
            ("std:HP3", "std:HB2", "HPKE: X-Wing / X25519"),
            ("std:HB2", "std:B2", "X25519: HPKE / this paper's envelope"),
            ("std:HP1", "std:P1", "ML-KEM-768: HPKE / this paper's envelope"),
            ("std:HP3", "std:P3", "X-Wing: HPKE / this paper's envelope"),
            ("circl:P1", "std:P1", "ML-KEM-768: CIRCL / standard library")):
        c = v[f"{a}/{b}"]
        rows.append([text, both(c), VERDICT[c["rule"]], margins(c)])
    tex_table(out / "tab-nativelibs.tex", ["Comparison", "Throughput ratio", "Rule",
                                           "Equivalent at"], rows, "lccc")

    rows = []
    for key, _, text in NETWORK:
        g, p = d["W"][key]["get:500"], d["W"][key]["put:128"]
        rows.append([text, num(g["cells"]["B2"]["ops_per_s"], -1),
                     num(g["cells"]["B2"]["client_host_cpu_pct"]), both(g), VERDICT[g["rule"]],
                     num(p["cells"]["B2"]["ops_per_s"], -1), both(p), VERDICT[p["rule"]]])
    tex_table(out / "tab-network.tex",
              ["Added condition", "X25519 req/s", "CPU (\\%)", "ML-KEM / X25519", "Rule",
               "X25519 req/s", "ML-KEM / X25519", "Rule"], rows, "lrrcc|rcc",
              " & \\multicolumn{4}{c|}{64\\,KiB GET, 500 workers} & "
              "\\multicolumn{3}{c}{64\\,KiB PUT, 128 workers}")

    rows = []
    for cell, text in (("get:128", "GET, 2$\\times$128 workers"),
                       ("get:500", "GET, 2$\\times$500 workers"),
                       ("put:128", "PUT, 2$\\times$128 workers")):
        y, load = d["Y"][cell], d["Yload"][cell]
        rows.append([text, num(y["total_ops"]["B2"], -1), num(load["cpu_pct"]),
                     num(statistics.fmean(h["B2"]["client_host_cpu_pct"] for h in y["hosts"])),
                     both(y["P1/B2"]), "equivalent" if y["P1/B2"]["p5_holm"] < 0.05 else "inconclusive",
                     both(y["P3/B2"])])
    tex_table(out / "tab-distributed.tex",
              ["64\\,KiB objects", "X25519 req/s", "Server CPU (\\%)", "Client CPU (\\%)",
               "ML-KEM-768 / X25519", "Verdict", "X-Wing / X25519"], rows, "lrrrccc")


def earlier_macros() -> dict[str, str]:
    """Values the earlier scripts wrote for the paper."""
    names = {}
    for f in ("revision.tex", "audit.tex"):
        for line in (OUT / f).read_text().splitlines():
            if line.startswith("\\newcommand"):
                key, value = line[len("\\newcommand{\\"):].split("}{", 1)
                names[key] = value[:-1]
    return names


def control_ratios() -> dict:
    """P1/B2 of the earlier saturated cells, from the macros the paper already uses."""
    names = earlier_macros()

    def get(name: str, interval_name: str) -> tuple:
        lo, hi = names[interval_name].strip("[]").replace("--", ",").split(",")
        return float(names[name]), float(lo), float(hi)
    return {"x86": get("RevHotRatio", "RevHotCI"), "arm": get("ArmHotRatio", "ArmHotCI"),
            "go": get("AudNOneMlkemThr", "AudNOneMlkemThrCI"),
            "one": get("AudBindReleasedRatio", "AudBindReleasedCI")}


def forest(d: dict, out: Path) -> None:
    """One picture of the whole question: ML-KEM / X25519 for 64 KiB GET in every setting."""
    old = control_ratios()
    c = lambda x: (x["ratio"], *x["ci90"])
    groups = [
        ("Python client, liboqs binding", [
            ("AWS, x86", old["x86"]), ("AWS, Graviton3", old["arm"]),
            ("Azure, x86", c(d["Q"]["500"]["vs_B2"]["P1"])),
            ("Azure, Altra (50 repetitions)", c(d["S"]["get:500"])),
            ("Azure, x86, 120 s, collector on", c(d["X2"])),
            ("Azure, x86, +50 ms round trip", c(d["W"]["w2"]["get:500"])),
            ("Azure, x86, 1 Gbit/s", c(d["W"]["w5"]["get:500"])),
            ("Azure, four-node store", c(d["Y"]["get:500"]["P1/B2"]))]),
        ("Python client, one call", [
            ("AWS, liboqs", old["one"]), ("Azure, liboqs", c(d["U"]["get:500"]["H1/B2"])),
            ("Azure, OpenSSL", c(d["U"]["get:500"]["O1/B2"]))]),
        ("Native reader", [
            ("AWS, one core, Go library", old["go"]),
            ("Azure, one core, Go library", c(d["V"]["std:P1/std:B2"])),
            ("Azure, one core, HPKE", c(d["V"]["std:HP1/std:HB2"])),
            ("Azure, one core, CIRCL", c(d["V"]["circl:P1/circl:B2"])),
            ("Azure, 16 cores", c(d["T"]["16:100"]["P1/B2"])),
            ("Azure, 16 cores, GOGC=800", c(d["T"]["16:800"]["P1/B2"]))])]
    fig, ax = plt.subplots(figsize=(5.4, 4.2))
    y, ticks, labels = 0.0, [], []
    for title, items in groups:
        ax.text(-0.02, y, title, fontsize=9, fontweight="bold", color=INK, va="center", ha="right",
                transform=ax.get_yaxis_transform())
        y -= 1
        for label, (ratio, lo, hi) in items:
            ax.errorbar([ratio], [y], xerr=[[ratio - lo], [hi - ratio]], color=COLOR["P1"],
                        marker="o", markersize=4, capsize=2, elinewidth=1.2)
            ax.text(1.063, y, f"{ratio:.3f}", fontsize=8.5, color=INK, va="center")
            ticks.append(y)
            labels.append(label)
            y -= 1
        y -= 0.3
    ax.axvspan(0.95, 1.05, color="#e9e6f5", zorder=0)
    ax.axvline(1.0, color=INK2, linewidth=0.6)
    ax.set_yticks(ticks)
    ax.set_yticklabels(labels, fontsize=8.5)
    ax.text(1.063, 0, "ratio", fontsize=8.5, fontweight="bold", color=INK, va="center")
    ax.set_xlim(0.88, 1.06)
    ax.set_ylim(y + 0.6, 0.8)
    ax.set_xlabel("throughput ratio ML-KEM-768 / X25519, 64 KiB GET")
    ax.grid(axis="y", visible=False)
    fig.savefig(out / "fig-summary.pdf")
    plt.close(fig)


def cores(d: dict, out: Path) -> None:
    fig, ax = plt.subplots(figsize=(3.5, 2.4))
    xs = range(5)
    for pair, colour, marker, name in (("P1/B2", COLOR["P1"], "o", "ML-KEM-768"),
                                       ("P3/B2", REV_COLOR["P3"], "s", "X-Wing")):
        c = [d["T"][k][pair] for k, _ in SETTINGS]
        ys = [v["ratio"] for v in c]
        err = [[v["ratio"] - v["ci90"][0] for v in c], [v["ci90"][1] - v["ratio"] for v in c]]
        ax.errorbar(xs, ys[:5], yerr=[e[:5] for e in err], color=colour, marker=marker,
                    markersize=4, capsize=2, linewidth=1.3, label=name)
        ax.errorbar([5 + (0.08 if pair == "P3/B2" else -0.08)], ys[5:],
                    yerr=[e[5:] for e in err], color=colour, marker=marker, markersize=4,
                    capsize=2, markerfacecolor="white")
    ax.axhspan(0.95, 1.05, color="#e9e6f5", zorder=0)
    ax.axhline(1.0, color=INK2, linewidth=0.6)
    ax.set_xticks(range(6))
    ax.set_xticklabels([f"{c}\n" for c in (1, 2, 4, 8, 16)] + ["16\nGOGC=800"])
    ax.set_ylim(0.78, 1.06)
    ax.set_xlim(-0.3, 5.6)
    ax.axvline(4.5, color=INK2, linewidth=0.6, linestyle=":")
    ax.set_xlabel("cores given to the native reader")
    ax.set_ylabel("throughput ratio to X25519")
    ax.legend(loc="lower center", ncol=2, fontsize=8.5, bbox_to_anchor=(0.5, 1.0))
    fig.savefig(out / "fig-cores.pdf")
    plt.close(fig)


def main() -> None:
    global OUT
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path("paper/generated"))
    OUT = parser.parse_args().out
    d = json.loads(DECISIONS.read_text())
    m = Macros()
    macro_numbers(d, m)
    lines, tests = components_table(OUT)     # the code grew after numbers.tex was written
    m.add("AzLocTotal", num(lines))
    m.add("AzTestCount", num(tests))
    m.write(OUT / "azure.tex")
    tables(d, OUT)
    forest(d, OUT)
    cores(d, OUT)
    print(f"wrote {len(m.names)} macros, 6 tables and 2 figures to {OUT}")


if __name__ == "__main__":
    main()
