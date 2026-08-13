"""Six-domain skill emblem — band per domain, progress within it, and the ladder.

Design notes live in the vault at wiki/living/technical/skill-system.md. The two
rules that shape this module:

  * Bands are CAPABILITY SETS, not hours. A band is a lookup against real material
    ("E = the 13 Braver precalc chapters"), so it cannot be miscalibrated the way an
    invented hour threshold can. XP-as-hours was the first thing the design review
    killed, on the spec's own numbers.

  * The scale is ABSOLUTE and only grows. The original design normalised the outer
    ring to the highest band reached across all six domains, which means levelling
    one domain visibly *shrinks* the other five though nothing about them changed —
    a bug all three reviewers found independently, and the display punishes you at
    the exact moment you should feel good.

Progress within a band is computed live from the same files the rest of the
dashboard reads. Nothing here stores a second copy of anything.
"""
from config import DASHBOARD_DATA
from __future__ import annotations

import json
from pathlib import Path

VAULT = Path(DASHBOARD_DATA)
CONF = VAULT / "data/skills/domains.json"


def _load(p: Path) -> dict:
    return json.loads(p.read_text(encoding="utf-8"))


def _progress(spec: dict) -> tuple[float, str]:
    """(fraction 0..1 through the current band, a short human 'where you are')."""
    kind = spec.get("kind")

    if kind == "precalc_chapters":
        prog = _load(VAULT / "data/progress.json")["topics"]
        of = spec.get("of", 13)
        done = sum(1 for t in list(prog.values())[:of] if t.get("done"))
        return done / of, f"{done}/{of} chapters"

    if kind == "informatik_regions":
        # The denominator is the CURRENT BAND's exercises, not the course's — that
        # is the emblem's unit everywhere. Said plainly, because "4/8 exercises"
        # against a 49-exercise course reads as a claim about the course.
        import informatik
        band = spec.get("band", "E")
        cfg = _load(VAULT / "data/skills/software.json")
        # Band membership lives in software.json — one source of truth, shared with
        # the Informatik page's named ladder, so the two can't drift apart.
        want = {r["id"] for r in cfg.get("regions", []) if r.get("band") == band}
        want |= set(spec.get("regions", []))          # explicit override still wins
        rs = [r for r in informatik.regions("informatik1") if r["id"] in want]
        done = sum(r["done"] for r in rs)
        tot = sum(r["total"] for r in rs) or 1
        # A band is not only coursework. Entry-level software also means git on your
        # own project and a debugger instead of print statements — named in
        # software.json's band_extra_nodes and read from the field roadmap.
        extra = cfg.get("band_extra_nodes", {}).get(band, [])
        if extra:
            rm = _load(VAULT / "data/skills/software-roadmap.json")
            got = set(rm.get("already_done") or [])
            tot += len(extra)
            done += sum(1 for n in extra if n in got)
        # One clean fact, like every other row. The "· N/49 in the course" second
        # number was there to defend a band-E denominator that was too small; the
        # band is honestly sized now, so the label stops arguing with itself.
        return done / tot, f"{done}/{tot} exercises"

    if kind == "track_topics":
        p = VAULT / f"data/progress-{spec['track']}.json"
        s = _load(p)["summary"]
        tot = s["total"] or 1
        return s["done"] / tot, f"{s['done']}/{s['total']} projects"

    if kind == "battery":
        # Physical's band is the WEAK LINK across measured capacities, not a mean —
        # a band is a conjunctive claim, and an average lets a strength hide a hole.
        # The fill is the MEDIAN progress through that band, so the bottom of D and
        # the edge of C do not draw identically. Capacities he has no instrument
        # for (grip) are deferred, not counted as a gap he failed to close.
        import physical
        s = physical.summary()
        est = sum(1 for c in s["capacities"] if c["estimated"])
        hard = s["measured"] - est
        where = (f"{hard}/{s['total']} measured" + (f" +{est} est" if est else ""))
        return (s["band_progress"] or 0.0), where

    if kind == "roadmap":
        # Progress from a domain's own roadmap: nodes listed in `already_done`
        # over the total. Building earns this because the dashboard project is
        # largely behind him — the physical making is not, which is why the band
        # stays low while the count is no longer zero.
        r = _load(VAULT / f"data/skills/{spec['domain']}-roadmap.json")
        total = sum(len(x.get("nodes", [])) for x in r.get("regions", [])) or 1
        done = len(r.get("already_done", []))
        return done / total, f"{done}/{total} nodes"

    if kind == "static":
        of = spec.get("of", 1) or 1
        return spec.get("done", 0) / of, f"{spec.get('done', 0)}/{of} lessons"

    return 0.0, "not started"


def next_action(d: dict) -> dict | None:
    """What to actually do next in this domain.

    A domain with a live queue points at the queue, not at its roadmap: the row is
    read as an instruction, and 'Version control for one person' is not the
    instruction for someone halfway through week 2 of C++. The roadmap answers
    what to do next only where there is no queue to be in the middle of."""
    import roadmap
    kind = d.get("progress", {}).get("kind")

    if kind == "informatik_regions":
        import informatik
        todo = [e for e in informatik._all_exercises("informatik1").values()
                if not e.get("optional") and not e.get("done")]
        if todo:
            e = min(todo, key=lambda x: (x["week"], x["id"]))
            return {"name": f"{e.get('title') or e['id']} · week {e['week']}",
                    "href": f"/informatik/informatik1/week/{e['week']}"}

    if kind == "precalc_chapters":
        prog = _load(VAULT / "data/progress.json")["topics"]
        nxt = next((n for n, t in prog.items() if not t.get("done")), None)
        if nxt:
            return {"name": nxt, "href": "/track/math"}

    if kind == "track_topics":
        p = VAULT / f"data/progress-{d['progress']['track']}.json"
        prog = (_load(p) or {}).get("topics") or {}
        nxt = next((n for n, t in prog.items() if not t.get("done")), None)
        if nxt:
            return {"name": nxt, "href": f"/track/{d['progress']['track']}"}

    return roadmap.next_for(d["id"])


def emblem() -> dict:
    """Per-domain position, field depth, and where that domain's bands actually sit.

    Everything radial is in ONE unit — equivalent deliberate-practice hours — scaled
    against the deepest field. That makes the three marks mean different things
    honestly rather than mixing units:

      * ghost radius  = how deep this field is (`field_hours`, researched per domain)
      * band ticks    = where E/D/C/B/A fall *in this field*, which differs enormously:
                        Electronics reaches C at 300 h, mathematics at 1,500 h
      * fill radius   = where he currently is

    The fills are tiny. That is the true picture — he is between 0.1% and 7% into
    every one of these — and it is what he asked the chart to show.
    """
    cfg = _load(CONF)
    bands = cfg["bands"]
    span = max(d.get("field_hours") or 0 for d in cfg["domains"]) or 1
    out = []
    for d in cfg["domains"]:
        band = d.get("band")
        if d.get("progress", {}).get("kind") == "battery" and not band:
            import physical                    # computed from measurements, never hand-set
            band = physical.summary()["band"]
        frac, where = _progress(d.get("progress", {}))
        field = d.get("field_hours") or 0
        at = d.get("at_hours") or 0
        ladder = d.get("ladder", {})
        bi = bands.index(band) if band in bands else None
        out.append({
            "id": d["id"], "name": d["name"], "band": band,
            "band_index": bi,
            # The home panel's ONE radial variable (D2): position on the band
            # ladder, 0..1. Monotone by construction — promotion raises the
            # integer term, so no improving action can ever shrink the mark.
            # `frac` survives only inside this term and in the row bars.
            "rung_pos": round(((bi + frac) / len(bands)) if bi is not None else 0.0, 4),
            "frac": round(frac, 4), "where": where, "next": next_action(d),
            "field_hours": field, "at_hours": at,
            "reach": at / span,                       # 0..1 of the deepest field
            "extent": field / span,                   # 0..1 — the ghost
            "pct_of_field": round(100 * at / field, 2) if field else 0.0,
            "ticks": [{"band": b, "at": h / span} for b, h in ladder.items()],
            "band_means": d.get("band_means", ""),
            "next_band": d.get("next_band", ""),
            "thousand": d.get("thousand", ""),
            "anchor": d.get("anchor", ""),
            "note": d.get("note", ""),
            "source": d.get("source"),
        })
    return {"bands": bands, "span": span, "domains": out}
