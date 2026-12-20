"""House style for the generated tables: no vertical rules, a rule under each group heading.

Paragraph columns are set ragged right. booktabs rules leave gaps in vertical lines, so a '|' in a column specification prints as a broken
line. This step removes them and puts \\cmidrule lines under \\multicolumn headings instead. It runs
after the asset scripts, changes no number, and leaves a table that already has the style alone.
Usage: python analysis/table_style.py [paper/generated]
"""
import re
import sys
from pathlib import Path


def style(text: str) -> str:
    lines = text.split("\n")
    out = []
    for line in lines:
        if line.startswith(r"\begin{tabular}"):
            line = line.replace("|", "")
            line = re.sub(r"(?<!arraybackslash\})p\{", r">{\\raggedright\\arraybackslash}p{", line)
        line = re.sub(r"(\\multicolumn\{\d+\}\{[^}]*?)\|(\})", r"\1\2", line)
        out.append(line)
    for i, line in enumerate(out):
        if r"\multicolumn" not in line or not line.rstrip().endswith(r"\\"):
            continue
        if i + 1 < len(out) and out[i + 1].startswith((r"\cmidrule", r"\midrule", r"\bottomrule")):
            continue
        if i == 0 or not out[i - 1].startswith(r"\toprule"):
            continue                                    # a section heading inside the body
        column, rules = 1, []
        for cell in line.rstrip()[:-2].split("&"):
            m = re.search(r"\\multicolumn\{(\d+)\}", cell)
            span = int(m.group(1)) if m else 1
            if span > 1:
                rules.append(rf"\cmidrule(lr){{{column}-{column + span - 1}}}")
            column += span
        if rules:
            out[i] = line + "\n" + " ".join(rules)
    return "\n".join(out)


if __name__ == "__main__":
    folder = Path(sys.argv[1] if len(sys.argv) > 1 else "paper/generated")
    for path in sorted(folder.glob("tab-*.tex")):
        old = path.read_text()
        new = style(old)
        if new != old:
            path.write_text(new)
            print("styled", path.name)
