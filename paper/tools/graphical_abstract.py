"""Graphical abstract of the journal submission, from the paper's generated numbers."""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "analysis"))
from make_paper_assets import COLOR, INK, INK2, plt  # noqa: E402

text = "".join((ROOT / f"paper/generated/{f}.tex").read_text() for f in ("revision", "azure"))
M = dict(re.findall(r"\\newcommand\{\\(\w+)\}\{(.*)\}", text))
ROWS = [("Python, usual binding (x86)", "AzQBinding"), ("Python, one call (x86)", "AzQOneCall"),
        ("Python, usual binding (ARM Altra)", "AzRBinding"),
        ("Go, standard library, one core", "AzVStd"), ("Go, CIRCL library, one core", "AzVCircl"),
        ("Four-node store, two clients", "AzYGetHot")]

fig = plt.figure(figsize=(13.28, 5.6), dpi=200)
fig.text(0.03, 0.91, "What does post-quantum key encapsulation cost in object storage?",
         fontsize=21, weight="bold", color=INK)
for y, head, body in (
        (0.77, "Setting", "Every object is encrypted on the client\nunder its own key, protected by ML-KEM-768\n"
                          "(post-quantum) or X25519 (classical)."),
        (0.51, "Result", "The loss depends on the library and on how\nit is called. It appears mainly when the\nclient CPU is busy."),
        (0.24, "Always paid", f"{M['RevMetaIntrinsic'].replace('{,}', ',')} more bytes per stored object.")):
    fig.text(0.03, y, head, fontsize=15, weight="bold", color=INK)
    fig.text(0.03, y - 0.025, body, fontsize=14, color=INK2, va="top", linespacing=1.35)
ax = fig.add_axes((0.66, 0.17, 0.31, 0.62))
ax.axvspan(0.95, 1.05, color="#e8e8f4", lw=0)
ax.axvline(1, color=INK2, lw=1)
for i, (label, key) in enumerate(ROWS):
    y, value = len(ROWS) - 1 - i, float(M[key])
    lo, hi = map(float, M[key + "CI"].split("--"))
    ax.plot([lo, hi], [y, y], color=COLOR["P1"], lw=2.5)
    ax.plot(value, y, "o", ms=9, color=COLOR["P1"])
    ax.text(value, y + 0.24, f"{value:.3f}", ha="center", fontsize=12, color=INK,
            bbox={"facecolor": "#e8e8f4" if value > 0.96 else "none", "lw": 0, "pad": 1})
ax.set_yticks(range(len(ROWS)), [r[0] for r in reversed(ROWS)], fontsize=13)
ax.set_ylim(-0.5, len(ROWS) - 0.3)
ax.set_xlim(0.88, 1.055)
ax.tick_params(axis="x", labelsize=12)
ax.set_xlabel("64 KiB read throughput, ML-KEM / X25519\n(90 % intervals; shaded: within 5 %)", fontsize=13)
ax.grid(False)
fig.savefig(ROOT / "paper/submission/graphical-abstract.png", dpi=200)
fig.savefig(ROOT / "paper/submission/graphical-abstract.pdf")
