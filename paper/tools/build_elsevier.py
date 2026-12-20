"""Build the anonymous Elsevier (Computers and Electrical Engineering) manuscript from the IEEE source.

Review is double-anonymised: names, affiliations, CRediT roles and funding belong on the separate
title page, so this file holds none of them and the build stops if one is left.

Reads paper/main.tex, swaps the IEEE front and back matter for elsarticle's, and writes a flat
folder paper/elsevier/ (Elsevier's submission system does not accept subfolders): main.tex, the
generated macro files, tables and figures it uses, references.bib and elsarticle-num.bst.
The body text is copied unchanged; every edit below is an asserted substitution.
Usage: python paper/tools/build_elsevier.py [path/to/elsarticle-num.bst]
"""
import pathlib
import re
import shutil
import sys

PAPER = pathlib.Path(__file__).resolve().parents[1]
OUT = PAPER / "elsevier"
BST = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else OUT / "elsarticle-num.bst"

src = (PAPER / "main.tex").read_text()


def sub(text, old, new):
    if text.count(old) != 1:
        sys.exit(f"expected exactly one match for: {old[:70]!r}")
    return text.replace(old, new)


def between(text, start, end, new):
    """Replace text[start .. end] inclusive of both markers."""
    i, j = text.index(start), text.index(end) + len(end)
    return text[:i] + new + text[j:]


HIGHLIGHTS = [line[2:].strip().replace("%", r"\,\%").replace(" \\,", r"\,")
              for line in (PAPER / "submission/highlights.md").read_text().splitlines()
              if line.startswith("- ")]
# The editor asks for a description of the changes at the front of the revised paper. It quotes the
# review, so revision-summary.tex is not in the repository.
FRONT = r"""\InputIfFileExists{revision-summary.tex}{}{}
\begin{frontmatter}

\title{Benchmarking Post-Quantum Key Encapsulation in S3-Compatible Object Storage under Client Concurrency}

ABSTRACT

\begin{highlights}
""" + "\n".join(rf"\item {h}" for h in HIGHLIGHTS) + r"""
\end{highlights}

\begin{keyword}
ML-KEM \sep hybrid KEM \sep envelope encryption \sep client-side encryption \sep
cloud storage security \sep equivalence testing \sep performance evaluation
\end{keyword}

\end{frontmatter}"""

BACK = r"""\section*{Data availability}
DATA

"""

text = src
text = sub(text, r"\documentclass[conference]{IEEEtran}", r"\documentclass[review,12pt]{elsarticle}")
text = sub(text, r"\usepackage[hidelinks]{hyperref}",
           "\\usepackage[hidelinks]{hyperref}\n\\journal{Computers and Electrical Engineering}\n"
           "\\emergencystretch=3em")
text = sub(text, "\\url{https://github.com/revanthreddy0906/pqc-object-store}; it has no persistent "
           "identifier.", "[link withheld for double-anonymised review; it is given on the title "
           "page]; it has no\npersistent identifier.")
text = text.replace("generated/", "")

abstract = text[text.index(r"\begin{abstract}"):text.index(r"\end{abstract}") + len(r"\end{abstract}")]
text = between(text, r"\title{", r"\end{IEEEkeywords}", FRONT.replace("ABSTRACT", abstract))

data = text[text.index(r"\section*{Data and Code Availability}"):text.index(r"\bibliographystyle{IEEEtran}")]
data_body = data.split("\n", 1)[1].strip()
text = between(text, r"\section*{Data and Code Availability}", r"\bibliographystyle{IEEEtran}",
               BACK.replace("DATA", data_body) + r"\bibliographystyle{elsarticle-num}")

# Single-column review layout: shrink wide tables to the text width (never enlarge narrow ones),
# keep column-width figures at a readable size, and let long URLs break.
text = sub(text, r"\usepackage{url}", r"\usepackage{xurl}" + "\n\\usepackage{adjustbox}")
text = text.replace(r"\resizebox{\columnwidth}{!}{", r"\adjustbox{max width=\textwidth}{")
text = re.sub(r"(?m)^\\input\{(tab-[^}]+)\}$", r"\\adjustbox{max width=\\textwidth}{\\input{\1}}", text)
text = re.sub(r"(\\begin\{tabular\}.*?\\end\{tabular\})",
              r"\\adjustbox{max width=\\textwidth}{\1}", text, flags=re.S)
text = re.sub(r"\\begin\{(table|figure|algorithm)(\*?)\}\[t\]", r"\\begin{\1\2}[!htbp]", text)
text = text.replace(r"\includegraphics[width=\columnwidth]", r"\includegraphics[width=0.75\textwidth]")

assert "IEEE" not in re.sub(r"IEEE Xplore", "", text), "IEEE command left over"
for name in ("Revanth", "Lingala", "Chaitanya", "Gangadhara", "Srujan", "Saarthak", "Vainavi",
             "revanthreddy0906", "cbit"):
    if name.lower() in text.lower():
        sys.exit(f"identifying string left: {name}")

# flat output folder
OUT.mkdir(exist_ok=True)
for f in OUT.iterdir():
    if f.is_file() and not f.name.startswith(".") and (f.name != BST.name or BST.parent != OUT):
        if f.name != "revision-summary.tex":
            f.unlink()
(OUT / "main.tex").write_text(text)
used = set(re.findall(r"\\(?:input|includegraphics(?:\[[^]]*\])?)\{([^}]+)\}", text))
for name in sorted(used):
    shutil.copy(PAPER / "generated" / name, OUT / name)
shutil.copy(PAPER / "references.bib", OUT / "references.bib")
if BST.parent != OUT:
    shutil.copy(BST, OUT / "elsarticle-num.bst")
print(f"wrote {OUT/'main.tex'} and {len(used)} generated files")
