"""Braver cheatsheets — a second, standalone dashboard at /cheats.

Content lives in cheatsheets/*.md, one file per chapter, with a tiny YAML-ish
frontmatter block (title / book / part / order / status). Rendered with a
minimal built-in markdown converter (no external dependency) + KaTeX on the
client (inline and display math delimiters).

status: studied | current | ahead — drives the badge on the index.
"""
from __future__ import annotations

import html
import re
from pathlib import Path

DIR = Path(__file__).parent / "cheatsheets"

BOOKS = {
    "PMD": "Precalculus Made Difficult",
    "FFC": "Full Frontal Calculus",
}


# ---------------------------------------------------------------- frontmatter

def _parse(path: Path) -> dict:
    raw = path.read_text(encoding="utf-8")
    meta = {"title": path.stem, "book": "PMD", "part": "", "order": 99, "status": "ahead"}
    body = raw
    if raw.startswith("---"):
        head, _, body = raw[3:].partition("\n---")
        for line in head.strip().splitlines():
            k, _, v = line.partition(":")
            meta[k.strip()] = v.strip()
    meta["order"] = int(meta.get("order", 99))
    meta["slug"] = path.stem
    meta["body"] = body.strip()
    return meta


# ------------------------------------------------------- mini markdown → HTML

def _inline(s: str) -> str:
    """Bold/italic/code on an already HTML-escaped line. Math is left alone —
    KaTeX reads the escaped text (it handles &amp;, &lt; fine via auto-render)."""
    s = re.sub(r"`([^`]+)`", r"<code>\1</code>", s)
    s = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", s)
    s = re.sub(r"(?<![\w\\])\*([^*\n]+)\*(?!\w)", r"<em>\1</em>", s)
    return s


def render(md: str) -> str:
    out: list[str] = []
    lines = md.splitlines()
    i, n = 0, len(lines)
    in_ul = in_ol = False

    def close_lists():
        nonlocal in_ul, in_ol
        if in_ul:
            out.append("</ul>"); in_ul = False
        if in_ol:
            out.append("</ol>"); in_ol = False

    while i < n:
        line = lines[i]
        stripped = line.strip()

        # fenced code
        if stripped.startswith("```"):
            close_lists()
            i += 1
            code: list[str] = []
            while i < n and not lines[i].strip().startswith("```"):
                code.append(html.escape(lines[i])); i += 1
            out.append("<pre><code>" + "\n".join(code) + "</code></pre>")
            i += 1
            continue

        # table: header row + |---| separator
        if stripped.startswith("|") and i + 1 < n and re.match(r"^\|[\s:|-]+\|?$", lines[i + 1].strip()):
            close_lists()
            def cells(row: str) -> list[str]:
                return [c.strip() for c in row.strip().strip("|").split("|")]
            out.append('<div class="tablewrap"><table>')
            out.append("<thead><tr>" + "".join(f"<th>{_inline(html.escape(c))}</th>" for c in cells(stripped)) + "</tr></thead><tbody>")
            i += 2
            while i < n and lines[i].strip().startswith("|"):
                out.append("<tr>" + "".join(f"<td>{_inline(html.escape(c))}</td>" for c in cells(lines[i])) + "</tr>")
                i += 1
            out.append("</tbody></table></div>")
            continue

        if not stripped:
            close_lists()
            i += 1
            continue

        if stripped.startswith("### "):
            close_lists(); out.append(f"<h3>{_inline(html.escape(stripped[4:]))}</h3>")
        elif stripped.startswith("## "):
            close_lists(); out.append(f"<h2>{_inline(html.escape(stripped[3:]))}</h2>")
        elif stripped.startswith("# "):
            close_lists(); out.append(f"<h1>{_inline(html.escape(stripped[2:]))}</h1>")
        elif stripped in ("---", "***"):
            close_lists(); out.append("<hr>")
        elif stripped.startswith("> "):
            close_lists(); out.append(f"<blockquote>{_inline(html.escape(stripped[2:]))}</blockquote>")
        elif stripped.startswith("- "):
            if not in_ul:
                close_lists(); out.append("<ul>"); in_ul = True
            out.append(f"<li>{_inline(html.escape(stripped[2:]))}</li>")
        elif re.match(r"^\d+\. ", stripped):
            if not in_ol:
                close_lists(); out.append("<ol>"); in_ol = True
            out.append(f"<li>{_inline(html.escape(re.sub(r'^\\d+\\. ', '', stripped)))}</li>")
        else:
            close_lists(); out.append(f"<p>{_inline(html.escape(stripped))}</p>")
        i += 1

    close_lists()
    return "\n".join(out)


# ------------------------------------------------------------------- listing

def _all() -> list[dict]:
    return sorted((_parse(p) for p in DIR.glob("*.md")),
                  key=lambda m: (m["book"] != "PMD", m["order"]))


def index() -> list[dict]:
    """[{book, book_title, parts: [{part, sheets: [meta…]}]}] for the index page."""
    books: list[dict] = []
    for book in ("PMD", "FFC"):
        sheets = [m for m in _all() if m["book"] == book]
        if not sheets:
            continue
        parts: list[dict] = []
        for m in sheets:
            if not parts or parts[-1]["part"] != m["part"]:
                parts.append({"part": m["part"], "sheets": []})
            parts[-1]["sheets"].append(m)
        books.append({"book": book, "book_title": BOOKS[book], "parts": parts})
    return books


def get(slug: str) -> dict | None:
    path = DIR / f"{slug}.md"
    if not path.exists():
        return None
    meta = _parse(path)
    sheets = _all()
    idx = next(i for i, m in enumerate(sheets) if m["slug"] == slug)
    meta["prev"] = sheets[idx - 1] if idx > 0 else None
    meta["next"] = sheets[idx + 1] if idx + 1 < len(sheets) else None
    meta["html"] = render(meta["body"])
    meta["book_title"] = BOOKS.get(meta["book"], meta["book"])
    return meta


# ---------------------------------------------------------------- the wall pack
# Ruthlessly-condensed cards for a physical study wall: print on A4, cut, tape up,
# reread daily. Each card = a formula (or few) + the one-line intuition — the essence
# of the cheatsheet, big enough to read across a room. `tag` groups by chapter; grows
# as chapters get studied. Edit freely — this is meant to be curated, not exhaustive.
WALL = [
    # ---- Ch.1 Fractions & factoring ----
    {"tag": "Ch.1", "title": "Quadratic formula",
     "tex": [r"x=\frac{-b\pm\sqrt{b^2-4ac}}{2a}"],
     "gist": "Completing the square, done once and for all. D=b²−4ac: >0 two roots, =0 one, <0 none."},
    {"tag": "Ch.1", "title": "Factoring patterns",
     "tex": [r"a^2-b^2=(a-b)(a+b)", r"a^3\pm b^3=(a\pm b)(a^2\mp ab+b^2)"],
     "gist": "GCF first, always. Only cancel FACTORS, never terms glued on by +."},
    {"tag": "Ch.1", "title": "Completing the square",
     "tex": [r"x^2+bx=\left(x+\tfrac{b}{2}\right)^2-\left(\tfrac{b}{2}\right)^2"],
     "gist": "Half the x-coefficient, square it. Every quadratic is a perfect square in disguise + a leftover."},
    # ---- Ch.2 Exponents & radicals ----
    {"tag": "Ch.2", "title": "Exponent laws",
     "tex": [r"a^m a^n=a^{m+n}\quad \frac{a^m}{a^n}=a^{m-n}\quad (a^m)^n=a^{mn}",
             r"a^0=1\qquad a^{-n}=\frac{1}{a^n}\qquad a^{m/n}=\sqrt[n]{a^m}"],
     "gist": "Just counting copies. Negative exponent = reciprocal, not negation."},
    {"tag": "Ch.2", "title": "Radical traps",
     "tex": [r"\sqrt{a^2}=|a|\qquad \sqrt{ab}=\sqrt{a}\,\sqrt{b}\ (a,b\ge0)"],
     "gist": "Roots DON'T split over sums: √(a+b) ≠ √a+√b. The freshman's dream (a+b)²=a²+b² is false."},
    # ---- Ch.3 Equations ----
    {"tag": "Ch.3", "title": "Solving — the reflexes",
     "tex": [r"x^2=k\ \Rightarrow\ x=\pm\sqrt{k}"],
     "gist": "Radical eqns: isolate the root, square, CHECK (squaring invents roots). Never divide by x — you lose x=0."},
    # ---- Ch.4 Coordinate geometry ----
    {"tag": "Ch.4", "title": "Distance · Midpoint · Slope",
     "tex": [r"d=\sqrt{(x_2-x_1)^2+(y_2-y_1)^2}",
             r"M=\left(\tfrac{x_1+x_2}{2},\tfrac{y_1+y_2}{2}\right)\quad m=\frac{\Delta y}{\Delta x}"],
     "gist": "One move: drop a right triangle on the two points. Distance = hypotenuse, slope = leg ratio."},
    {"tag": "Ch.4", "title": "Lines",
     "tex": [r"y=mx+b\qquad y-y_1=m(x-x_1)"],
     "gist": "Parallel: m₁=m₂. Perpendicular: m₁m₂=−1 (negative reciprocal). Vertical x=k has no slope."},
    {"tag": "Ch.4", "title": "The circle",
     "tex": [r"(x-h)^2+(y-k)^2=r^2"],
     "gist": "The distance formula frozen: all points at distance r from (h,k). Center is +h,+k (mind the minus)."},
    # ---- Ch.5 Functions (current) ----
    {"tag": "Ch.5", "title": "Domain — the 3 restrictions",
     "tex": [r"\tfrac{1}{x}:\ x\neq0\quad \sqrt{x}:\ x\ge0\quad \ln x:\ x>0"],
     "gist": "f(x) is a machine: f(a+h) shoves (a+h) through, parentheses and all. f(a+h) ≠ f(a)+f(h)."},
    {"tag": "Ch.5", "title": "Composition & inverse",
     "tex": [r"(f\circ g)(x)=f(g(x))", r"y=f(x)\ \to\ \text{swap }x,y\ \to\ \text{solve}=f^{-1}"],
     "gist": "Apply g first. Inverse mirrors across y=x, swaps domain/range. f⁻¹ ≠ 1/f."},
]


def wall_cards() -> list[dict]:
    return WALL
