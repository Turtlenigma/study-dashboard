"""Study-track logic: reading-frontier scope, section flags, exam-driven weak
topics + weekly consolidation (Math in Phase 1). The daily drill this once held is
retired — daily practice is the SRS deck in review.py; this module now scopes and
weights *exam* generation.

Scope rule: problems are drawn only from sections the learner has actually
studied (the `done` chapters in progress.json + read sections of the active one).
"""
from config import DASHBOARD_DATA
from __future__ import annotations

import json
import random
from datetime import date
from pathlib import Path

import db
import generate

VAULT = Path(DASHBOARD_DATA)

# progress.json topic order: first 13 = Braver Precalc (pool chapters 1..13),
# next 6 = Calculus, last 2 = Stochastik / Vektorgeometrie. The precalc pool
# only covers chapters 1..13, so only those map to drillable problems.
PRECALC_COUNT = 13


def _load(path: Path) -> dict:
    with path.open(encoding="utf-8") as f:
        return json.load(f)


def _pool(track_cfg: dict) -> list[dict]:
    return _load(VAULT / track_cfg["pool"])["exercises"]


def _pool_chapters(track_cfg: dict) -> tuple[dict[int, str], set[int], int | None]:
    """(chapter -> topic name, done chapters, active chapter) for the pooled
    precalc topics. Keyed on each topic's own "chapter" field, never on its list
    position — position stopped meaning chapter number once the independent
    exam blocks were moved ahead of calculus."""
    prog = _load(VAULT / track_cfg["progress_source"])
    names, done, active = {}, set(), None
    for name, t in prog.get("topics", {}).items():
        ch = t.get("chapter")
        if ch is None:
            continue
        names[ch] = name
        if t.get("done"):
            done.add(ch)
        elif active is None:
            active = ch
    return names, done, active

def studied_chapters(track_cfg: dict) -> set[int]:
    """Chapters in scope = done precalc chapters PLUS the active one (the first
    not-done chapter you're currently working through). Pool chapters are
    1-based by position in progress.json. (Coarse, chapter-level — used by the
    coverage display; generation uses studied_pool for section-level scope.)"""
    _names, done, active = _pool_chapters(track_cfg)
    if active:
        done.add(active)
    return done


def _active_frontier(track_cfg: dict, active_chapter: int) -> int:
    """How many book-exercises deep you are into the active chapter, from
    position.json. 0 if the chapter isn't started (or position points elsewhere)."""
    try:
        pos = _load(VAULT / "data/position.json").get(
            track_cfg.get("foundation_source", track_cfg["id"]))
    except FileNotFoundError:
        pos = None
    if not pos or pos.get("chapter") != active_chapter:
        return 0
    return pos.get("exercises_done", 0)


def studied_pool(track_cfg: dict) -> list[dict]:
    """The in-scope exercises generation may draw from — your reading frontier:
    every exercise of a DONE chapter, plus the exercises of the ACTIVE chapter that
    sit in sections you've actually reached (sections touched by book-exercises up
    to position's exercises_done). Nothing past the frontier leaks into a drill."""
    _names, done, active = _pool_chapters(track_cfg)
    pool = _pool(track_cfg)
    scoped = [e for e in pool if e["chapter"] in done]
    if active:
        frontier = _active_frontier(track_cfg, active)
        active_ex = [e for e in pool if e["chapter"] == active]
        covered = {e["section"] for e in active_ex if e.get("exercise", 0) <= frontier}
        scoped += [e for e in active_ex if e["section"] in covered]
    return scoped


def coverage_map(track_cfg: dict) -> list[dict]:
    """Ordered topic list with status (done / active / todo) for the grid.

    Each done cell also carries an `evidence` state, because a tick is a claim,
    not a demonstration: Ch.5 is ticked with zero attempts while Ch.1 is ticked
    at 75% over 60, and they used to render identically."""
    import learning
    ev = learning.chapter_evidence(track_cfg) if track_cfg.get("pool") else {}
    prog = _load(VAULT / track_cfg["progress_source"])
    topics = list(prog.get("topics", {}).items())
    groups = track_cfg.get("coverage_groups", [{"name": "Topics", "count": len(topics)}])
    out, idx, first_todo_marked = [], 0, False
    for g in groups:
        cells = []
        for _ in range(g["count"]):
            if idx >= len(topics):
                break
            name, t = topics[idx]
            done = bool(t.get("done"))
            status = "done" if done else ("active" if not first_todo_marked else "todo")
            if not done and not first_todo_marked:
                first_todo_marked = True
            e = ev.get(t.get("chapter")) or {}
            cells.append({"label": _short(name), "status": status, "idx": idx, "key": name,
                          "evidence": e.get("state"), "n": e.get("n"), "acc": e.get("acc")})
            idx += 1
        out.append({"name": g["name"], "cells": cells})
    return out


PROGRESS_MD = VAULT / "domains/work-and-growth/exam-prep-exams/progress.md"


def _sync_md_checkbox(key: str, done: bool) -> None:
    """Write a toggle through to progress.md — the vault's source of truth.
    The nightly vault-processor rebuilds progress.json from the md, so a tick
    that only lands in the json gets silently reverted at 03:00."""
    import re
    if not PROGRESS_MD.exists():
        return
    lines = PROGRESS_MD.read_text(encoding="utf-8").splitlines(keepends=True)
    pat = re.compile(r'^- \[([ x])\] (.+?)(?:\s+\*.*)?$')
    for i, line in enumerate(lines):
        m = pat.match(line.rstrip("\n"))
        if m and m.group(2).strip() == key:
            mark = "x" if done else " "
            lines[i] = line.replace(f"- [{m.group(1)}]", f"- [{mark}]", 1)
            PROGRESS_MD.write_text("".join(lines), encoding="utf-8")
            return


def toggle_chapter(track_cfg: dict, topic_idx: int) -> None:
    """Flip the done flag for the topic at topic_idx in progress.json."""
    path = VAULT / track_cfg["progress_source"]
    prog = _load(path)
    keys = list(prog["topics"].keys())
    if topic_idx < 0 or topic_idx >= len(keys):
        return
    key = keys[topic_idx]
    prog["topics"][key]["done"] = not prog["topics"][key].get("done", False)
    done_count = sum(1 for t in prog["topics"].values() if t.get("done"))
    prog["summary"]["done"] = done_count
    prog["summary"]["remaining"] = prog["summary"]["total"] - done_count
    from datetime import date as _date
    prog["updated"] = _date.today().isoformat()
    path.write_text(json.dumps(prog, indent=2), encoding="utf-8")
    if track_cfg["progress_source"] == "data/progress.json":
        _sync_md_checkbox(key, prog["topics"][key]["done"])


def _pos_key(track_cfg: dict) -> str:
    return track_cfg.get("foundation_source", track_cfg["id"])


def _log_position_history(chapter, done, total) -> None:
    from datetime import date as _date
    hist = VAULT / "data/position-history.jsonl"
    today = _date.today().isoformat()
    rows = []
    if hist.exists():
        rows = [json.loads(l) for l in hist.read_text().splitlines() if l.strip()]
    rows = [r for r in rows if r.get("date") != today]   # one entry per day
    rows.append({"date": today, "chapter": chapter, "exercises_done": done,
                 "exercises_total": total, "source": "dashboard"})
    rows.sort(key=lambda r: r["date"])
    hist.write_text("\n".join(json.dumps(r) for r in rows) + "\n")


def set_frontier(track_cfg: dict, exercises_done: int) -> dict:
    """Set the reading frontier (highest book-exercise reached in the active
    chapter). Clamps to the chapter's exercise range, persists to position.json
    and the daily history, and returns the fresh frontier_state for re-render."""
    fs = frontier_state(track_cfg)
    if not fs.get("active"):
        return fs
    n = max(0, min(int(exercises_done), fs["max_ex"]))
    path = VAULT / "data/position.json"
    pos = _load(path)
    key = _pos_key(track_cfg)
    m = pos.get(key, {})
    m["chapter"], m["exercises_done"] = fs["active"], n
    m.setdefault("exercises_total", fs["max_ex"])
    pos[key] = m
    path.write_text(json.dumps(pos, indent=2), encoding="utf-8")
    _log_position_history(fs["active"], n, m["exercises_total"])
    return frontier_state(track_cfg)


def set_frontier_to_section(track_cfg: dict, section: str) -> dict:
    """Mark a section (and everything before it) as read: set the frontier to that
    section's last exercise number."""
    fs = frontier_state(track_cfg)
    if not fs.get("active"):
        return fs
    active_ex = [e for e in _pool(track_cfg) if e["chapter"] == fs["active"]]
    nums = [e.get("exercise", 0) for e in active_ex if e["section"] == section]
    return set_frontier(track_cfg, max(nums)) if nums else fs


def seeded_sections(track_cfg: dict) -> set[str]:
    """'chapter:section' ids whose SRS concepts have already been auto-seeded
    (so completing a section seeds its cards exactly once)."""
    pos = _load(VAULT / "data/position.json").get(_pos_key(track_cfg), {})
    return set(pos.get("seeded_sections", []))


def mark_section_seeded(track_cfg: dict, sid: str) -> None:
    path = VAULT / "data/position.json"
    pos = _load(path); key = _pos_key(track_cfg)
    m = pos.setdefault(key, {})
    s = set(m.get("seeded_sections", [])); s.add(sid)
    m["seeded_sections"] = sorted(s); pos[key] = m
    path.write_text(json.dumps(pos, indent=2), encoding="utf-8")


def weak_sections(track_cfg: dict) -> set[str]:
    """Sections flagged 'redo until first-try' — kept in scope and drilled with
    priority. Stored as 'chapter:section' ids in position.json."""
    pos = _load(VAULT / "data/position.json").get(_pos_key(track_cfg), {})
    return set(pos.get("weak", []))


def _set_weak(track_cfg: dict, sec_id: str, on: bool) -> None:
    path = VAULT / "data/position.json"
    pos = _load(path)
    key = _pos_key(track_cfg)
    m = pos.setdefault(key, {})
    weak = set(m.get("weak", []))
    weak.add(sec_id) if on else weak.discard(sec_id)
    m["weak"] = sorted(weak)
    pos[key] = m
    path.write_text(json.dumps(pos, indent=2), encoding="utf-8")


def _chapter_sections(pool: list[dict], chapter: int):
    """Ordered unique sections of a chapter: [(slug, label, first_ex, last_ex)]."""
    ch_ex = [e for e in pool if e["chapter"] == chapter]
    out, seen = [], set()
    for e in sorted(ch_ex, key=lambda x: x.get("exercise", 0)):
        s = e["section"]
        if s in seen:
            continue
        seen.add(s)
        nums = [x.get("exercise", 0) for x in ch_ex if x["section"] == s]
        out.append((s, e.get("section_label", s), min(nums), max(nums)))
    return out


def frontier_state(track_cfg: dict) -> dict:
    """In-scope sections grouped by chapter, each with a 3-state status:
      'locked' (active chapter, not yet read) · 'done' (in scope) · 'weak' (redo).
    Plus the active chapter's frontier for the stepper."""
    names, done_ch, active = _pool_chapters(track_cfg)
    pool = _pool(track_cfg)
    weak = weak_sections(track_cfg)
    frontier = _active_frontier(track_cfg, active) if active else 0
    max_ex = max((e.get("exercise", 0) for e in pool if e["chapter"] == active), default=0) if active else 0

    groups = []
    for ch in sorted(done_ch | ({active} if active else set())):
        cells = []
        for slug, label, first, _last in _chapter_sections(pool, ch):
            unlocked = (ch in done_ch) or (first <= frontier)
            sid = f"{ch}:{slug}"
            state = "locked" if not unlocked else ("weak" if sid in weak else "done")
            cells.append({"slug": slug, "label": label, "state": state, "chapter": ch})
        groups.append({"chapter": ch, "name": names.get(ch, f"Ch.{ch}"), "cells": cells})

    return {"active": active,
            "chapter_name": names.get(active) if active else None,
            "done": frontier, "max_ex": max_ex, "n_weak": len(weak), "groups": groups}


def cycle_section(track_cfg: dict, chapter: int, slug: str) -> dict:
    """Click cycle: locked → done (unlock / advance frontier) → weak → done."""
    fs = frontier_state(track_cfg)
    cur = next((c for g in fs["groups"] for c in g["cells"]
                if c["chapter"] == chapter and c["slug"] == slug), None)
    if cur is None:
        return fs
    sid = f"{chapter}:{slug}"
    if cur["state"] == "locked":
        last = max(e.get("exercise", 0) for e in _pool(track_cfg)
                   if e["chapter"] == chapter and e["section"] == slug)
        set_frontier(track_cfg, last)
    elif cur["state"] == "done":
        _set_weak(track_cfg, sid, True)
    else:  # weak → cleared back to normal done
        _set_weak(track_cfg, sid, False)
    return frontier_state(track_cfg)


def _short(name: str) -> str:
    name = name.replace("**", "").strip()
    # "Ch.1 Fractions and So Forth" -> "Ch.1"; gap blocks -> first word
    if name.startswith("Ch."):
        return name.split(" ", 1)[0] if " " in name else name
    return name.split(" ")[0].rstrip("—").strip()


# (The daily drill is retired — replaced by the SRS card deck in review.py.
#  studied_pool / weak_sections / weak_topics below still scope & weight exam generation.)


# ── exam-derived weak topics (labels) + weekly consolidation ────────────────

FLAG_HISTORY = "data/flag-history.jsonl"


def weak_topics(track_cfg: dict) -> set[str]:
    """Free-text topic labels the student is weak on, derived from exam misses.
    Feeds generation emphasis (drill + exam). Distinct from the slug-based frontier
    red flags (weak_sections)."""
    pos = _load(VAULT / "data/position.json").get(_pos_key(track_cfg), {})
    return set(pos.get("weak_topics", []))


def set_weak_topics(track_cfg: dict, topics) -> None:
    path = VAULT / "data/position.json"
    pos = _load(path); key = _pos_key(track_cfg)
    m = pos.setdefault(key, {})
    m["weak_topics"] = sorted(set(topics))
    pos[key] = m
    path.write_text(json.dumps(pos, indent=2), encoding="utf-8")


def _flag_rows() -> list[dict]:
    p = VAULT / FLAG_HISTORY
    return [json.loads(l) for l in p.read_text().splitlines() if l.strip()] if p.exists() else []


def apply_exam_to_flags(track_cfg: dict, exam: dict) -> dict:
    """On exam completion (incl. retakes): missed topics → weak; topics gotten right
    that were weak → consolidated. Idempotent — recomputed each time from the state
    coming INTO this week (the prior week's weak set), so re-sitting an exam updates
    the flags cleanly rather than compounding. Snapshots to flag-history."""
    week, track = exam.get("week"), track_cfg["id"]
    rows = _flag_rows()
    prior = [r for r in rows if r.get("track") == track and r.get("week", "") < week]
    weak_before = set(prior[-1]["weak_after"]) if prior else set()
    missed = {p["section"] for p in exam["problems"] if p.get("result") == "missed"}
    got = {p["section"] for p in exam["problems"] if p.get("result") == "got"}
    consolidated = (weak_before & got) - missed   # was weak, now solid
    persistent = weak_before & missed             # still weak
    newly_weak = missed - weak_before             # new weak spots
    weak_after = (weak_before | missed) - consolidated
    set_weak_topics(track_cfg, weak_after)
    snap = {"week": week, "track": track, "source": "exam", "score_pct": exam.get("score_pct"),
            "weak_before": sorted(weak_before), "weak_after": sorted(weak_after),
            "newly_weak": sorted(newly_weak), "consolidated": sorted(consolidated),
            "persistent": sorted(persistent)}
    rows = [r for r in rows if not (r.get("week") == week and r.get("track") == track)]
    rows.append(snap)
    rows.sort(key=lambda r: (r.get("track", ""), r.get("week", "")))
    (VAULT / FLAG_HISTORY).write_text("\n".join(json.dumps(r) for r in rows) + "\n")
    return snap


def apply_review_to_flags(track_cfg: dict, got: set, missed: set, chapter: int) -> dict:
    """Consolidate-ONLY flag update from a completed chapter review: a currently-weak
    topic the student got right (and did NOT also miss in the same review) is cleared.
    Never adds a weak flag, never touches mastery/attempts — so passing reviews can
    only help, and grinding them can't game the signal upward. Logged to flag-history
    (source 'chapter-review') with today's date so the exam chain picks it up as the
    state coming into the next exam."""
    track = track_cfg["id"]
    weak_before = set(weak_topics(track_cfg))
    consolidated = (weak_before & set(got)) - set(missed)
    if not consolidated:
        return {"consolidated": []}
    weak_after = weak_before - consolidated
    set_weak_topics(track_cfg, weak_after)
    snap = {"week": date.today().isoformat(), "track": track, "source": "chapter-review",
            "chapter": chapter, "score_pct": None,
            "weak_before": sorted(weak_before), "weak_after": sorted(weak_after),
            "newly_weak": [], "consolidated": sorted(consolidated), "persistent": []}
    rows = _flag_rows()
    rows.append(snap)
    rows.sort(key=lambda r: (r.get("track", ""), r.get("week", "")))
    (VAULT / FLAG_HISTORY).write_text("\n".join(json.dumps(r) for r in rows) + "\n")
    return snap


def flag_snapshot(track_cfg: dict, week: str) -> dict | None:
    """The flag-mutation record for one exam week (newly_weak / consolidated /
    persistent) — shown on the exam review page as 'what this exam changed'."""
    rows = [r for r in _flag_rows()
            if r.get("track") == track_cfg["id"] and r.get("week") == week]
    return rows[-1] if rows else None


def consolidation(track_cfg: dict) -> dict:
    """Week-over-week flag comparison for the track page, plus the CONSOLIDATION SPEED
    — how fast exams turn weak topics solid (topics consolidated per exam sat)."""
    hist = sorted([r for r in _flag_rows() if r.get("track") == track_cfg["id"]],
                  key=lambda r: r.get("week", ""))
    exams = [r for r in hist if r.get("source", "exam") == "exam"]   # speed is per-exam only
    n = len(exams)
    total_consolidated = sum(len(r.get("consolidated", [])) for r in exams)
    speed = round(total_consolidated / n, 2) if n else 0.0
    return {"weeks": hist, "current_weak": sorted(weak_topics(track_cfg)),
            "latest": hist[-1] if hist else None,
            "n_exams": n, "total_consolidated": total_consolidated, "speed": speed}


