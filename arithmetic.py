"""Calculator-less by-hand arithmetic — one problem at a time, on demand.

Pure number generation (no LLM). A problem is identified by a short random token
and regenerated deterministically from that token, so grading an answer needs no
storage and no session: the token round-trips through the form.

Kinds:
  - 6-digit ÷ 2-digit   = whole number            (schriftliches Dividieren)
  - 7-digit ÷ 3-digit   = whole number
  - 5-digit ÷ 2-digit   = terminating decimal, 1–3 places
  - 3-digit × 2-digit   = product                 (schriftliches Multiplizieren)
"""
from __future__ import annotations

import random
import secrets
from fractions import Fraction
from math import gcd

# 2-digit divisors whose only prime factors are 2 and 5 → division always terminates,
# which is what lets a 5-digit ÷ 2-digit land on a clean 1–3-place decimal.
SMOOTH_2DIGIT = [10, 16, 20, 25, 32, 40, 50, 64, 80]

KINDS = ["w6", "w7", "dec", "mul"]


def _whole_div(rng: random.Random, ndigits: int, dlo: int, dhi: int) -> tuple[str, str]:
    """A `ndigits`-digit dividend ÷ [dlo,dhi]-divisor with an exact whole quotient."""
    lo, hi = 10 ** (ndigits - 1), 10 ** ndigits - 1
    while True:
        d = rng.randint(dlo, dhi)
        qlo, qhi = -(-lo // d), hi // d          # ceil(lo/d) .. floor(hi/d)
        if qlo > qhi:
            continue
        q = rng.randint(qlo, qhi)
        n = d * q
        if lo <= n <= hi:
            return f"{n} ÷ {d}", str(q)


def _decimal_div(rng: random.Random) -> tuple[str, str]:
    """5-digit ÷ 2-digit landing on a terminating decimal of 1–3 places (not whole)."""
    lo, hi = 10000, 99999
    while True:
        d = rng.choice(SMOOTH_2DIGIT)
        s = d // gcd(d, 1000)                     # n must be a multiple of s for ≤3 dp
        nlo, nhi = -(-lo // s), hi // s
        n = s * rng.randint(nlo, nhi)
        if not (lo <= n <= hi) or n % d == 0:     # in range and NOT a whole result
            continue
        ans = f"{n / d:.3f}".rstrip("0").rstrip(".")
        places = len(ans.split(".")[1]) if "." in ans else 0
        if 1 <= places <= 3:
            return f"{n} ÷ {d}", ans


def _mult(rng: random.Random) -> tuple[str, str]:
    """3-digit × 2-digit column multiplication."""
    a = rng.randint(100, 999)
    b = rng.randint(12, 99)
    return f"{a} × {b}", str(a * b)


def one(token: str | None = None) -> dict:
    """One problem. Same token always regenerates the same problem."""
    token = token or secrets.token_hex(4)
    rng = random.Random("arith:" + token)
    kind = rng.choice(KINDS)
    if kind == "w6":
        prompt, answer = _whole_div(rng, 6, 10, 99)
        label = "6-digit ÷ 2-digit · whole"
    elif kind == "w7":
        prompt, answer = _whole_div(rng, 7, 100, 999)
        label = "7-digit ÷ 3-digit · whole"
    elif kind == "dec":
        prompt, answer = _decimal_div(rng)
        label = "5-digit ÷ 2-digit · 1–3 decimals"
    else:
        prompt, answer = _mult(rng)
        label = "3-digit × 2-digit · multiply"
    return {"token": token, "prompt": prompt, "answer": answer, "kind": label}


def _norm(s: str):
    """Numeric-equality normaliser so '4.4720' == '4.472' and '012345' == '12345'."""
    try:
        return Fraction(str(s).strip().replace(",", "."))
    except (ValueError, ZeroDivisionError):
        return None


def check(token: str, given: str) -> dict:
    """Regenerate the problem from its token and grade the given answer."""
    p = one(token)
    g = _norm(given)
    correct = g is not None and g == _norm(p["answer"])
    return {"correct": correct, "your_answer": (given or "").strip(), **p}
