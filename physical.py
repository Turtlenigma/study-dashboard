"""Physical test battery — dated measurements, banded against real norm tables.

Design notes in the vault at wiki/living/technical/skill-system.md §7. The rules
that shape this module:

  * **Only a measurement moves a level.** Elapsed time never lowers a band; it
    widens staleness and invites a re-test. Inferring decay from the calendar is
    billing him for time passing, which is the failure that killed the SRS deck.

  * **Each capacity states its own reference class**, because they genuinely
    differ — ACSM percentiles are a clinical population, StrengthLevel is
    self-reported lifters, and pull-ups have no population norms at all. The
    previous spec printed a self-declared non-source under a "grounded" heading.

  * **Cadence follows detraining half-lives**, not convenience: aerobic capacity
    goes stale in 8 weeks, strength in 6 months.

Entries are append-only in the vault. Nothing is ever overwritten, so a re-test
that comes back lower is recorded as information rather than hidden.
"""
from config import DASHBOARD_DATA
from __future__ import annotations

import json
from datetime import date, datetime
from pathlib import Path

VAULT = Path(DASHBOARD_DATA)
NORMS = VAULT / "data/skills/physical-norms.json"
LOG = VAULT / "data/physical-tests.jsonl"


def _norms() -> dict:
    return json.loads(NORMS.read_text(encoding="utf-8"))


def capacities() -> list[dict]:
    return _norms()["capacities"]


def band_meanings() -> dict[str, str]:
    """What each rung claims, so the ladder is legible on the page rather than
    being a letter the reader has to take on faith."""
    return _norms().get("bands", {})


def entries() -> list[dict]:
    if not LOG.exists():
        return []
    out = []
    for line in LOG.read_text(encoding="utf-8").splitlines():
        if line.strip():
            out.append(json.loads(line))
    return sorted(out, key=lambda e: e["day"])


def e1rm(weight: float, reps: int) -> float:
    """Epley. A working weight is not a 1RM: 3x8 at 57.5 kg is an e1RM near 73.
    Recording the rep count and deriving the max is the difference between a
    measurement and a 27% understatement."""
    if not reps or reps <= 1:
        return weight
    return round(weight * (1 + reps / 30.0), 1)


def record(day: str, values: dict[str, float], bodyweight: float | None,
           note: str = "", reps: dict[str, int] | None = None) -> None:
    """Append one dated test session. Blank fields are simply absent — a session
    that only measured grip records only grip, rather than zeroing the rest.
    `reps` marks a value as an N-rep working set, converted to e1RM on read."""
    row = {"day": day or date.today().isoformat(),
           "ts": datetime.now().isoformat(timespec="seconds"),
           "values": {k: v for k, v in values.items() if v is not None},
           "bodyweight": bodyweight, "note": note.strip()}
    if reps:
        row["reps"] = {k: v for k, v in reps.items() if v and v > 1}
    LOG.parent.mkdir(parents=True, exist_ok=True)
    with LOG.open("a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")


def _band(cap: dict, value: float, bodyweight: float | None) -> str | None:
    if value is None:
        return None
    v = value
    if cap.get("relative"):
        if not bodyweight:
            return None
        v = value / bodyweight
    bands = cap["bands"]
    if cap.get("lower_is_better"):
        for b in bands:                       # ordered best -> worst by max
            if v <= b["max"]:
                return b["band"]
        return bands[-1]["band"]
    best = None
    for b in bands:                           # ordered worst -> best by min
        if v >= b["min"]:
            best = b["band"]
    return best


def _percentile(cap: dict, v: float | None) -> int | None:
    """Where this value sits in the adult-male population, interpolated between
    the capacity's published anchor points. Returns None when the capacity
    declares it has no honest percentile (BIA body fat) or carries no anchors."""
    pts = cap.get("percentiles")
    if v is None or not pts or cap.get("no_percentile"):
        return None
    pts = sorted(pts, key=lambda p: p[0])           # by value, ascending
    if cap.get("lower_is_better"):
        pts = [(x, 100 - p) for x, p in pts]
    if v <= pts[0][0]:
        return int(round(pts[0][1]))
    if v >= pts[-1][0]:
        return int(round(pts[-1][1]))
    for (x0, p0), (x1, p1) in zip(pts, pts[1:]):
        if x0 <= v <= x1:
            t = 0 if x1 == x0 else (v - x0) / (x1 - x0)
            return int(round(p0 + t * (p1 - p0)))
    return None


def _potential(cap: dict, v: float | None) -> int | None:
    """0 = the deconditioned floor, 100 = a realistic human ceiling. Works in
    both directions because floor/ceiling are stated directionally."""
    lo, hi = cap.get("floor"), cap.get("ceiling")
    if v is None or lo is None or hi is None or hi == lo:
        return None
    return max(0, min(100, int(round(100 * (v - lo) / (hi - lo)))))


ORDER = "EDCBAS"


def _band_progress(cap: dict, v: float | None) -> float | None:
    """How far this value sits from its band's lower edge to the next band's edge,
    0..1. This is what the emblem fills with: 'in band D' is a wide claim, and the
    bottom of D and the edge of C should not draw identically."""
    b = _band_of_value(cap, v)
    if b is None:
        return None
    edges = _edges(cap)                       # {band: (enter_at, next_band_at)}
    lo, hi = edges.get(b, (None, None))
    if lo is None or hi is None or hi == lo:
        return 1.0 if lo is not None else None
    return max(0.0, min(1.0, (v - lo) / (hi - lo)))


def _edges(cap: dict) -> dict[str, tuple[float | None, float | None]]:
    """Per band: (value where it starts, value where the next band starts). Both
    directions, so lower-is-better capacities describe the same shape."""
    bands = cap["bands"]
    out: dict[str, tuple[float | None, float | None]] = {}
    if cap.get("lower_is_better"):
        # Listed best -> worst by max. You ENTER a band at its own max (drop below
        # 27% and you are in D) and leave it at the next-better band's max.
        for i, b in enumerate(bands):
            out[b["band"]] = (b["max"], bands[i - 1]["max"] if i else None)
    else:
        for i, b in enumerate(bands):
            out[b["band"]] = (b["min"], bands[i + 1]["min"] if i + 1 < len(bands) else None)
    return out


def _band_of_value(cap: dict, v: float | None) -> str | None:
    """_band() without the bodyweight step — v is already the banded quantity."""
    if v is None:
        return None
    bands = cap["bands"]
    if cap.get("lower_is_better"):
        for b in bands:
            if v <= b["max"]:
                return b["band"]
        return bands[-1]["band"]
    best = None
    for b in bands:
        if v >= b["min"]:
            best = b["band"]
    return best


def _bodyfat_latest() -> tuple[float | None, str | None]:
    """Composition comes from the Beurer export, not hand entry — it is the one
    capacity already measured automatically."""
    p = VAULT / "data/body-comp.json"
    if not p.exists():
        return None, None
    s = json.loads(p.read_text(encoding="utf-8"))["summary"]
    return s["bodyfat"]["current"], s["current_date"]


def status() -> list[dict]:
    """Per capacity: latest value, its band, how old it is, and whether it's due."""
    log = entries()
    today = date.today()
    bw = next((e["bodyweight"] for e in reversed(log) if e.get("bodyweight")), None)
    if bw is None:
        p = VAULT / "data/body-comp.json"
        if p.exists():
            bw = json.loads(p.read_text(encoding="utf-8"))["summary"]["weight"]["current"]

    out = []
    for cap in capacities():
        reps, estimated = None, False
        if cap.get("auto"):
            val, day = _bodyfat_latest()
        else:
            val, day = None, None
            for e in reversed(log):
                if cap["id"] in e["values"]:
                    val, day = e["values"][cap["id"]], e["day"]
                    reps = (e.get("reps") or {}).get(cap["id"])
                    if reps:
                        val = e1rm(val, reps)
                    break
        # No measurement, but the training data says something. An estimate that can
        # be corrected beats a battery of tests he has no intention of running —
        # it is labelled as an estimate everywhere and a real test always wins.
        if val is None and cap.get("estimate"):
            val, estimated = cap["estimate"]["value"], True
        age = (today - date.fromisoformat(day)).days if day else None
        # Percentile and potential read the *banded* quantity: for the relative
        # lifts that is kg/bw, not kg, or a 57.5 kg bench would score as a number
        # on a bodyweight-multiple scale.
        scored = (val / bw if (cap.get("relative") and val and bw) else val)
        available = cap.get("available", True)
        out.append({
            **{k: cap[k] for k in ("id", "name", "unit", "cadence", "reference_class",
                                   "caveat", "source")},
            "auto": bool(cap.get("auto")), "relative": bool(cap.get("relative")),
            "value": val, "day": day, "age_days": age,
            "from_reps": reps if not cap.get("auto") else None,
            "band": _band(cap, val, bw),
            "ratio": round(val / bw, 2) if (cap.get("relative") and val and bw) else None,
            "percentile": _percentile(cap, scored),
            "potential": _potential(cap, scored),
            "band_progress": _band_progress(cap, scored),
            "available": available,
            "unavailable_reason": cap.get("unavailable_reason", ""),
            "estimated": estimated,
            "estimate_basis": cap.get("estimate", {}).get("basis", ""),
            "stale": available and not estimated and age is not None and age > cap["stale_days"],
            "never": val is None,
            "stale_days": cap["stale_days"],
        })
    return out


# Cadence of the home-page checkpoint. Deliberately shorter than any capacity's
# `stale_days`: the row asks "have you sat the battery lately", it does not claim
# a band has decayed. Only a measurement moves a band (see the module docstring).
TEST_PERIOD_DAYS = 14


def test_tile() -> dict:
    """The home TODAY row for the physical battery — biweekly, done/not-done.

    Same contract as `review.daily_status` and `exams.status` so the three rows
    of the Today card are interchangeable: label, done, sub, meta, link.
    """
    log = entries()
    last = date.fromisoformat(log[-1]["day"]) if log else None
    age = (date.today() - last).days if last else None
    done = age is not None and age < TEST_PERIOD_DAYS
    s = summary()
    if done:
        sub = f"logged {age}d ago · next in {TEST_PERIOD_DAYS - age}d"
    elif age is not None:
        sub = f"due — last logged {age}d ago"
    else:
        sub = "due — nothing measured yet"
    return {"kind": "physique", "label": "Physique test", "done": done, "sub": sub,
            "meta": f"{s['measured']}/{s['total']}", "link": "/physical"}


MAT = VAULT / "data/mat-time.jsonl"


def log_mat(day: str, discipline: str, hours: float, note: str = "") -> None:
    """One line per session he actually went to. No schedule, no target, no
    cadence — he trains when he trains, and a tracker that scolds him for the
    gaps would be measuring the wrong thing."""
    row = {"day": day or date.today().isoformat(), "discipline": discipline.strip(),
           "hours": float(hours), "note": note.strip()}
    MAT.parent.mkdir(parents=True, exist_ok=True)
    with MAT.open("a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")


def mat_time() -> dict:
    if not MAT.exists():
        return {"sessions": [], "hours": 0.0, "disciplines": [], "last": None}
    rows = [json.loads(l) for l in MAT.read_text(encoding="utf-8").splitlines() if l.strip()]
    rows.sort(key=lambda r: r["day"])
    return {"sessions": rows,
            "hours": round(sum(r["hours"] for r in rows), 1),
            "disciplines": sorted({r["discipline"] for r in rows}),
            "last": rows[-1] if rows else None}


def history(cap_id: str) -> list[dict]:
    return [{"day": e["day"], "value": e["values"][cap_id]}
            for e in entries() if cap_id in e["values"]]


def summary() -> dict:
    """`total` counts only capacities he can actually measure — grip has no
    dynamometer, and counting a test he cannot take as a gap he has not closed
    is the same error as billing him for time passing."""
    st = status()
    live = [c for c in st if c["available"]]
    measured = [c for c in live if not c["never"]]
    pcts = [c["percentile"] for c in measured if c["percentile"] is not None]
    pots = [c["potential"] for c in measured if c["potential"] is not None]
    progs = [c["band_progress"] for c in measured if c["band_progress"] is not None]
    # The band is the WEAK LINK across measured capacities, not a mean — a band is
    # a conjunctive claim, and an average lets a strength hide a hole.
    # Ties inside the weakest band break on progress through it, so "the weak
    # link" names the axis actually holding the level down.
    weakest = min((c for c in measured if c["band"]), default=None,
                  key=lambda c: (ORDER.index(c["band"][0]), c["band_progress"] or 0))
    return {"capacities": st, "bodyweight": next(
        (e["bodyweight"] for e in reversed(entries()) if e.get("bodyweight")), None),
        "measured": len(measured),
        "total": len(live),
        "band": weakest["band"] if weakest else None,
        "weakest": weakest["name"] if weakest else None,
        # Median, not mean: one hole should not be averaged away, and one strong
        # axis should not carry the picture either.
        "percentile": _median(pcts),
        "potential": _median(pots),
        "band_progress": _median(progs),
        "deferred": [c for c in st if not c["available"]],
        "due": [c for c in live if c["never"] or c["stale"]]}


def _median(xs: list):
    if not xs:
        return None
    xs = sorted(xs)
    n = len(xs)
    return xs[n // 2] if n % 2 else (xs[n // 2 - 1] + xs[n // 2]) / 2
