"""Track loading + coverage logic.

A *track* is the core unit of the dashboard. Two kinds:
  - study : topic checklist (coverage), problem pool, SRS cards, exams, readiness
  - metric : has a logged time-series of numbers and a chart

Status drives the home layout:
  - active   -> full card at the top
  - inactive -> compact chip lower down (doesn't crowd the top)

Coverage source of truth is the vault (progress.md -> progress.json). We read it,
we never own it.
"""
from config import DASHBOARD_DATA
from __future__ import annotations

import json
from pathlib import Path

import learning

VAULT = Path(DASHBOARD_DATA)
TRACKS_DIR = VAULT / "data" / "tracks"

# Display order on the home page.
SKILLS = ["arduino"]   # skill-kind tracks shown in the MAKING section

ORDER = [
    "math", "physics", "eth",            # active study
    "arduino",                           # making / skill
    "german", "english", "chemistry",    # inactive study
    "biology", "history", "geography",
    "body-recomp", "gym",                # life
]


def _read_json(path: Path) -> dict:
    with path.open(encoding="utf-8") as f:
        return json.load(f)


def load_track(track_id: str) -> dict | None:
    path = TRACKS_DIR / f"{track_id}.json"
    if not path.exists():
        return None
    cfg = _read_json(path)
    # Active study tracks with a progress source get a live mastery gauge.
    if cfg.get("kind") == "study" and cfg.get("status") == "active" and cfg.get("progress_source"):
        cov = _coverage(cfg)
        factor = cfg.get("readiness_factor")
        # the mastery this gauge reflects (ETH derives from math's, via foundation_source)
        src = _read_json(TRACKS_DIR / f"{cfg['foundation_source']}.json") if cfg.get("foundation_source") else cfg
        base = learning.current_mastery(src) * 100
        if factor:
            # discount to a grounded readiness (ETH foundation); floored at 1%.
            cov["pct"] = max(1, round(base * factor))
            cov["foot"] = cfg.get("gauge_foot", "")
        else:
            cov["pct"] = round(base, 1)
            cov["foot"] = _mastery_foot(cfg, cov)
        cfg["coverage"] = cov
    # Skill tracks: a plain completion checklist. No exam scope, no problem pool,
    # no accuracy model — percent done is the honest number, so don't dress it as mastery.
    if cfg.get("kind") == "skill" and cfg.get("progress_source"):
        cov = _coverage(cfg)
        if cov:
            cov["xp"] = _skill_xp(cfg)
            nxt = f" · next: {cov['next_topic']}" if cov.get("next_topic") else ""
            cov["foot"] = f"{cov['done']}/{cov['total']} done · {cov['xp']['earned']} XP{nxt}"
            cfg["coverage"] = cov
    # Active metric tracks with a data source get a chart-ready time series.
    if cfg.get("kind") == "metric" and cfg.get("status") == "active" and cfg.get("data_source"):
        cfg["chart"] = _chart(cfg)
    return cfg


def _skill_xp(cfg: dict) -> dict:
    """XP earned vs available on a skill track. Items carry their own weight via
    an "xp" key in the progress file; anything without one counts as 10."""
    path = VAULT / cfg["progress_source"]
    if not path.exists():
        return {"earned": 0, "total": 0}
    topics = _read_json(path).get("topics", {})
    earned = sum(t.get("xp", 10) for t in topics.values() if t.get("done"))
    total = sum(t.get("xp", 10) for t in topics.values())
    return {"earned": earned, "total": total}


def _skill_cell(idx: int, name: str, t: dict) -> dict:
    return {"idx": idx, "name": name, "label": name.split(" ", 1)[0],
            "done": bool(t.get("done")), "xp": t.get("xp", 10),
            "teaches": t.get("teaches", ""), "hive": bool(t.get("hive"))}


def skill_map(cfg: dict) -> list[dict]:
    """Skill-track items grouped by the track's coverage_groups. Each cell carries
    its own weight, what it teaches, and whether it feeds a downstream build — the
    study coverage map can't be reused because it is keyed to pool chapters."""
    path = VAULT / cfg["progress_source"]
    if not path.exists():
        return []
    items = list(_read_json(path).get("topics", {}).items())
    groups = cfg.get("coverage_groups") or [{"name": "Items", "count": len(items)}]
    out, i = [], 0
    for g in groups:
        cells = []
        for _ in range(int(g.get("count", 0))):
            if i >= len(items):
                break
            cells.append(_skill_cell(i, *items[i]))
            i += 1
        if cells:
            out.append({"name": g.get("name", ""), "cells": cells})
    if i < len(items):          # groups under-count the file — never hide items
        out.append({"name": "Ungrouped",
                    "cells": [_skill_cell(j, *items[j]) for j in range(i, len(items))]})
    return out


def skill_milestones(cfg: dict) -> list[dict]:
    """Reward gates on a skill track: doing "at" items unlocks the label.
    Declared in the track json ("milestones"); progress read live so the
    lock flips the moment the qualifying project is ticked."""
    ms = cfg.get("milestones") or []
    if not ms or not cfg.get("progress_source"):
        return []
    path = VAULT / cfg["progress_source"]
    if not path.exists():
        return []
    done = sum(1 for t in _read_json(path).get("topics", {}).values() if t.get("done"))
    return [{**m, "done": done, "unlocked": done >= int(m.get("at", 0))} for m in ms]


def skill_next(cfg: dict) -> dict | None:
    """The first not-done item, with what it teaches — the one actionable line."""
    path = VAULT / cfg["progress_source"]
    if not path.exists():
        return None
    for i, (name, t) in enumerate(_read_json(path).get("topics", {}).items()):
        if not t.get("done"):
            return _skill_cell(i, name, t)
    return None


def load_all() -> list[dict]:
    seen = set()
    tracks = []
    for tid in ORDER:
        cfg = load_track(tid)
        if cfg:
            tracks.append(cfg)
            seen.add(tid)
    for path in sorted(TRACKS_DIR.glob("*.json")):
        if path.stem not in seen:
            tracks.append(load_track(path.stem))
    return tracks


def _coverage(cfg: dict) -> dict:
    """Read progress.json (the vault's checklist) and summarise coverage.

    Returns {total, done, pct, next_topic} or {} if unavailable.
    """
    src = cfg.get("progress_source")
    if not src:
        return {}
    path = VAULT / src
    if not path.exists():
        return {}
    data = _read_json(path)
    topics = data.get("topics", {})
    total = len(topics)
    done = sum(1 for t in topics.values() if t.get("done"))
    next_topic = None
    for name, t in topics.items():
        if not t.get("done"):
            next_topic = _clean_topic(name)
            break
    pct = round(100 * done / total) if total else 0
    return {"total": total, "done": done, "pct": pct, "next_topic": next_topic}


def _clean_topic(name: str) -> str:
    """Strip markdown emphasis the checklist uses for the gap blocks."""
    return name.replace("**", "").strip()


def _short_chapter(name: str) -> str:
    return name.split(" ", 1)[0] if name.startswith("Ch.") else name.split(" ")[0]


def _mastery_foot(cfg: dict, cov: dict) -> str:
    """Position-aware gauge subtitle: active chapter + in-chapter progress."""
    active = cov.get("next_topic")  # first not-done = the active chapter
    done, total = cov["done"], cov["total"]
    pos = None
    try:
        pos = _read_json(VAULT / "data/position.json").get(cfg["id"])
    except FileNotFoundError:
        pass
    if active and pos and pos.get("exercises_total"):
        return (f"{_short_chapter(active)} in progress · {pos['exercises_done']}/"
                f"{pos['exercises_total']} exercises · {done}/{total} chapters done")
    if active:
        return f"{done}/{total} chapters done · next: {_short_chapter(active)}"
    return f"{done}/{total} chapters done"


def _chart(cfg: dict) -> dict:
    """Load a metric track's time series and shape it for Chart.js.

    Returns chart-ready parallel arrays + the summary, or {} if unavailable.
    """
    src = cfg.get("data_source")
    if not src:
        return {}
    path = VAULT / src
    if not path.exists():
        return {}
    data = _read_json(path)
    series = data.get("series", [])
    return {
        "labels": [p["date"] for p in series],
        "weight": [p["weight"] for p in series],
        "bodyfat": [p["bodyfat"] for p in series],
        "muscle": [p["muscle"] for p in series],
        "water": [p["water"] for p in series],
        "summary": data.get("summary", {}),
    }
