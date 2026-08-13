"""Display-only math typesetting: plain-text ASCII math → LaTeX, rendered by KaTeX.

The generator and grader keep everything in plain text (sqrt(x), x^2, a/b, a*b) so
the local LLM emits reliable JSON and answer-matching stays simple. This module
turns that text into LaTeX ONLY at render time:

  * detects the math spans inside mixed prose ("Simplify (3/4+1/2)/(5/6).")
  * parses each span and emits LaTeX  (\\frac, \\sqrt, ^{}, \\cdot, \\left|\\right|)
  * wraps it in \\( ... \\) so KaTeX auto-render typesets it client-side

Prose passes through HTML-escaped. A span the parser can't handle falls back to a
light √/superscript prettify, never raw breakage. Underlying data is never changed.
"""
from __future__ import annotations

import re

from markupsafe import Markup, escape

# ── tokenizer ────────────────────────────────────────────────────────────────
_TOKEN = re.compile(r"""
    (?P<num>\d+(?:\.\d+)?)
  | (?P<func>sqrt|cbrt)
  | (?P<id>[A-Za-z](?:_[A-Za-z0-9]+)?)
  | (?P<op>[+\-*/^=])
  | (?P<lp>\()  | (?P<rp>\))
  | (?P<abs>\|)
  | (?P<ws>\s+)
""", re.VERBOSE)


def _tokens(s: str):
    out, i = [], 0
    while i < len(s):
        m = _TOKEN.match(s, i)
        if not m:
            return None                       # unknown char → not a clean math span
        i = m.end()
        kind = m.lastgroup
        if kind != "ws":
            out.append((kind, m.group()))
    return out


# ── recursive-descent parser → LaTeX ─────────────────────────────────────────
class _P:
    def __init__(self, toks):
        self.t, self.i = toks, 0

    def peek(self):
        return self.t[self.i] if self.i < len(self.t) else (None, None)

    def eat(self):
        tok = self.t[self.i]; self.i += 1; return tok

    def rel(self):                             # = (lowest precedence)
        out = self.expr()
        while self.peek()[1] == "=":
            self.eat()
            out += " = " + self.expr()
        return out

    def expr(self):                            # +/-
        out = self.mul()
        while self.peek()[1] in ("+", "-"):
            op = self.eat()[1]
            out += f" {op} " + self.mul()
        return out

    def mul(self):                             # * / and juxtaposition
        out = self.pow()
        while True:
            k, v = self.peek()
            if v in ("*", "/"):
                self.eat()
                rhs = self.pow()
                out = (f"\\frac{{{_strip_par(out)}}}{{{_strip_par(rhs)}}}" if v == "/"
                       else f"{out} \\cdot {rhs}")
            elif k in ("num", "id", "func", "lp", "abs"):   # implicit multiply: 8x, (a)(b)
                out += self.pow()
            else:
                break
        return out

    def pow(self):                             # ^
        base = self.unary()
        if self.peek()[1] == "^":
            self.eat()
            return f"{base}^{{{_strip_par(self.unary())}}}"
        return base

    def unary(self):
        if self.peek()[1] == "-":
            self.eat(); return "-" + self.unary()
        return self.atom()

    def atom(self):
        k, v = self.peek()
        if k == "num":
            self.eat(); return v
        if k == "id":
            self.eat(); return v
        if k == "func":
            self.eat()
            if self.peek()[0] != "lp":
                raise ValueError("func without (")
            inner = self._paren()
            cmd = "\\sqrt" if v == "sqrt" else "\\sqrt[3]"
            return f"{cmd}{{{_strip_par(inner)}}}"
        if k == "lp":
            return f"\\left({_strip_outer(self._paren())}\\right)"
        if k == "abs":
            self.eat()
            inner = self.expr()
            if self.peek()[0] != "abs":
                raise ValueError("unbalanced |")
            self.eat()
            return f"\\left|{_strip_par(inner)}\\right|"
        raise ValueError(f"unexpected {k} {v}")

    def _paren(self):
        self.eat()                              # (
        inner = self.expr()
        if self.peek()[0] != "rp":
            raise ValueError("missing )")
        self.eat()
        return f"\\left({_strip_outer(inner)}\\right)"


def _strip_par(s: str) -> str:
    """Drop a fully-wrapping \\left(...\\right) — redundant inside \\frac/^{}/sqrt."""
    return _strip_outer(s)


def _strip_outer(s: str) -> str:
    s = s.strip()
    if s.startswith("\\left(") and s.endswith("\\right)"):
        inner = s[len("\\left("):-len("\\right)")]
        if _balanced(inner):
            return inner
    return s


def _balanced(s: str) -> bool:
    depth = 0
    i = 0
    while i < len(s):
        if s.startswith("\\left(", i):
            depth += 1; i += 6; continue
        if s.startswith("\\right)", i):
            depth -= 1; i += 7
            if depth < 0:
                return False
            continue
        i += 1
    return depth == 0


def _to_latex(span: str) -> str | None:
    toks = _tokens(span)
    if not toks:
        return None
    try:
        p = _P(toks)
        out = p.rel()
        if p.i != len(toks):
            return None
        return out
    except (ValueError, IndexError):
        return None


# ── span detection in mixed prose ────────────────────────────────────────────
# Walk the text token by token; accumulate a math RUN out of math tokens (numbers,
# operators, parens, |, sqrt, single-letter variables) and the spaces between them,
# breaking on a prose word (2+ letters) or sentence punctuation. A run only counts
# as math if it carries a "hard" math token (operator/paren/number/func) — so a lone
# article like "a" stays prose.
_SCAN = re.compile(r"""
    (?P<func>sqrt|cbrt)\b
  | (?P<word>[A-Za-z]{2,}(?:['’][A-Za-z]+)?)
  | (?P<num>\d+(?:\.\d+)?)
  | (?P<var>[A-Za-z])
  | (?P<op>[+\-*/^=])
  | (?P<paren>[()])
  | (?P<abs>\|)
  | (?P<sp>\s+)
  | (?P<punc>[.,;:?!])
  | (?P<other>.)
""", re.VERBOSE)

_HARD = {"num", "op", "paren", "func", "abs"}
_MATH = _HARD | {"var"}
_NORMALIZE = str.maketrans({
    "−": "-", "—": "-", "–": "-", "‐": "-", "‑": "-",     # minus + dash variants
    "×": "*", "·": "*", "∙": "*", "∗": "*", "⋅": "*",      # multiply variants
    "÷": "/", "⁄": "/",                                     # divide / fraction slash
})


def _emit_run(buf: list, out: list) -> None:
    """Flush an accumulated math run: convert to LaTeX, or fall back to √/sup.
    Trailing spaces are pushed back to the output so prose spacing survives."""
    trailing = []
    while buf and buf[-1][0] == "sp":           # don't keep a trailing space inside
        trailing.append(buf.pop()[1])
    if buf:
        span = "".join(tok for _, tok in buf)
        if any(k in _HARD for k, _ in buf):
            latex = _to_latex(span)
            out.append("\\(" + latex + "\\)" if latex else str(_fallback(span)))
        else:                                   # only variables/spaces → prose
            out.append(str(escape(span)))
    out.extend(reversed(trailing))


def pretty(s) -> Markup:
    if s is None:
        return Markup("")
    text = str(s).translate(_NORMALIZE)
    out: list = []
    buf: list = []                              # current math run: list of (kind, tok)
    for m in _SCAN.finditer(text):
        kind, tok = m.lastgroup, m.group()
        if kind in _MATH:
            buf.append((kind, tok))
        elif kind == "sp":
            if buf:
                buf.append((kind, tok))         # interior space — keep if run continues
            else:
                out.append(tok)
        else:                                   # word / punctuation / other → break run
            _emit_run(buf, out); buf = []
            out.append(str(escape(tok)))
    _emit_run(buf, out)
    return Markup("".join(out))


_EXP_PAREN = re.compile(r"\^\(([^()]*)\)")
_EXP_SIMPLE = re.compile(r"\^(-?[0-9A-Za-z]+)")


def _fallback(s: str) -> Markup:
    """Light prettify for a span the LaTeX parser declined: √ + superscripts."""
    out = str(escape(s)).replace("sqrt", "√")
    out = _EXP_PAREN.sub(r"<sup>\1</sup>", out)
    out = _EXP_SIMPLE.sub(r"<sup>\1</sup>", out)
    return Markup(out)
