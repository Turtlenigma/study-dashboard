"""Weekly exam — with the biweekly one being binding and bigger scope.

Every week there's an exam (cumulative over everything you've studied). Every
OTHER week it's the **binding biweekly**: more problems, the milestone that the
pacing/learning layer treats as the real anchor. Off-weeks are lighter weeklies.

Unlike the daily drill (just the active chapter), exams are cumulative — they
keep earlier chapters warm, the spaced-repetition engine for the one-day paper.
"""
from config import DASHBOARD_DATA
from __future__ import annotations

import json
import re
from datetime import date, datetime, timedelta
from pathlib import Path

import db
import study
import generate

VAULT = Path(DASHBOARD_DATA)

WEEKLY_N = 16     # weekly exam size
BINDING_N = 20    # binding biweekly: bigger scope (the pacing anchor)


def _monday(d: date) -> date:
    return d - timedelta(days=d.weekday())


EPOCH = _monday(date(2026, 6, 8))  # week 0 (binding)


def week_key(today: date | None = None) -> str:
    return _monday(today or date.today()).isoformat()


def week_index(today: date | None = None) -> int:
    return (_monday(today or date.today()) - EPOCH).days // 7


def is_binding(today: date | None = None) -> bool:
    return week_index(today) % 2 == 0


def _pool(cfg: dict) -> list[dict]:
    with (VAULT / cfg["pool"]).open(encoding="utf-8") as f:
        return json.load(f)["exercises"]


def _build(cfg: dict, wk: str, binding: bool) -> list[dict]:
    scoped = study.studied_pool(cfg)  # section-level reading frontier (all studied)
    if not scoped:
        return []
    n = BINDING_N if binding else WEEKLY_N
    probs = generate.generate_or_fallback(scoped, n, prioritize=study.weak_sections(cfg),
                                          emphasize=study.weak_topics(cfg))
    tag = wk.replace("-", "")            # hyphen-free → clean path params
    for i, p in enumerate(probs, 1):     # unique ids per week's exam
        p["id"] = f"exam_{tag}_{i}"
    return probs


def _retake_num(pid: str) -> int:
    m = re.search(r"_r(\d+)_", pid or "")
    return int(m.group(1)) if m else 0


def fmt_duration(secs: int | None) -> str:
    """Seconds → '7m 32s' / '1h 04m'."""
    if secs is None:
        return ""
    m, s = divmod(int(secs), 60)
    h, m = divmod(m, 60)
    return f"{h}h {m:02d}m" if h else f"{m}m {s:02d}s"


def retake(cfg: dict) -> dict:
    """Re-sit this week's exam as a NEW timed sitting: fresh problems that are very
    similar to the originals (generated as variants), new ids so grading starts
    clean, and the clock + grades reset."""
    track, wk, binding = cfg["id"], week_key(), is_binding()
    cached = db.get_exam(wk, track)
    if not cached:
        return exam_view(cfg)
    orig, _ = cached
    rt = max((_retake_num(p["id"]) for p in orig), default=0) + 1
    exemplars = [{"id": p.get("id", f"o{i}"), "chapter": p.get("chapter"),
                  "section": p.get("section"), "section_label": p.get("section"),
                  "difficulty": p.get("difficulty", "medium"), "text": p["text"]}
                 for i, p in enumerate(orig)]
    probs = generate.generate_or_fallback(exemplars, len(orig),
                                          emphasize={p.get("section") for p in orig})
    tag = wk.replace("-", "")
    for i, p in enumerate(probs, 1):
        p["id"] = f"exam_{tag}_r{rt}_{i}"
    db.save_exam(wk, track, binding, probs)
    db.reset_exam_timing(wk, track)       # fresh clock for the re-sitting
    return exam_view(cfg)


def exam_view(cfg: dict) -> dict:
    """Current state of this week's exam (no grading side-effects). One of three
    states drives the page: not_started (Start gate) · in_progress (timed, answering)
    · reviewed (graded, analysed). Results live in the cached set after submit."""
    track, wk, binding = cfg["id"], week_key(), is_binding()
    cached = db.get_exam(wk, track)
    if cached is None:
        problems = _build(cfg, wk, binding)
        db.save_exam(wk, track, binding, problems)
    else:
        problems, binding = cached
    timing = db.get_exam_timing(wk, track) or {}
    state = ("not_started" if not timing.get("started_at")
             else "reviewed" if timing.get("completed_at") else "in_progress")
    elapsed = None
    if state == "in_progress":
        elapsed = int((datetime.now() - datetime.fromisoformat(timing["started_at"])).total_seconds())
    graded = sum(1 for p in problems if p.get("result"))
    got = sum(1 for p in problems if p.get("result") == "got")
    total = len(problems)
    return {
        "problems": problems, "total": total, "graded": graded, "got": got,
        "complete": graded == total and total > 0, "empty": total == 0,
        "binding": binding, "week": wk, "state": state,
        "started_at": timing.get("started_at"), "seconds": timing.get("seconds"),
        "elapsed": elapsed, "time_str": fmt_duration(timing.get("seconds")),
        "label": "Binding biweekly exam" if binding else "Weekly exam",
        "score_pct": round(100 * got / total) if total else 0,
        "flag_snap": study.flag_snapshot(cfg, wk) if state == "reviewed" else None,
    }


def start(cfg: dict) -> dict:
    """Begin the sitting: build the exam if needed and start the clock (once)."""
    track, wk, binding = cfg["id"], week_key(), is_binding()
    if db.get_exam(wk, track) is None:
        db.save_exam(wk, track, binding, _build(cfg, wk, binding))
    db.exam_start(wk, track)
    return exam_view(cfg)


def submit(cfg: dict, answers: dict[str, str]) -> dict:
    """End the sitting: stop the clock, grade EVERY problem at once (closed-book),
    record attempts + mistakes, then finalize flags + log. Blank answers count as
    missed; an auto-grade failure also counts missed but is fixable on the review
    page via the manual ✓/✗."""
    track, wk = cfg["id"], week_key()
    cached = db.get_exam(wk, track)
    if not cached:
        return exam_view(cfg)
    problems, binding = cached
    for p in problems:
        ua = (answers.get(p["id"]) or "").strip()
        p["your_answer"] = ua
        if not ua:
            p.update(verdict="blank", feedback="No answer given.",
                     result="missed", error_type="")
            v, etype = "blank", ""
        else:
            g = generate.grade_answer(p["text"], p.get("solution", ""), ua)
            v, etype = g["verdict"], g.get("error_type", "")
            if v == "error":           # couldn't auto-grade → missed; fixable on review
                p.update(verdict="error", feedback=g["feedback"], result="missed", error_type="")
            else:
                p.update(verdict=v, feedback=g["feedback"], error_type=etype,
                         result="got" if v == "correct" else "missed")
        db.record(track, p["id"], p["chapter"], p["section"], p["result"])
        db.record_mistake(track, "exam", p["id"], p["chapter"], p["section"], v, etype)
    db.save_exam(wk, track, binding, problems)
    db.exam_finish(wk, track)
    ev = exam_view(cfg)
    if ev["complete"]:
        _finalize(cfg, ev)
        ev = exam_view(cfg)            # refresh flag snapshot
    return ev


def mark(cfg: dict, problem_id: str, result: str) -> dict:
    """Manual correction on the review page (e.g. an auto-grade miss). Flips the
    stored result, re-records, and re-applies flags (idempotent)."""
    wk = week_key()
    cached = db.get_exam(wk, cfg["id"])
    problems = cached[0] if cached else []
    p = next((x for x in problems if x["id"] == problem_id), None)
    if p is None:
        raise KeyError(problem_id)
    p["result"] = result
    p["verdict"] = "correct" if result == "got" else "incorrect"
    db.save_exam(wk, cfg["id"], cached[1], problems)
    db.record(cfg["id"], problem_id, p["chapter"], p["section"], result)
    ev = exam_view(cfg)
    if ev["complete"]:
        _finalize(cfg, ev)
    return {**p, "result": result}


def _finalize(cfg: dict, ev: dict) -> None:
    """On exam completion: durable log + flag mutations. Idempotent — safe to call
    again after a manual correction (log_exam upserts on (week, track))."""
    track, wk = cfg["id"], ev["week"]
    db.log_exam(wk, track, ev["binding"], ev["got"], ev["total"])
    study.apply_exam_to_flags(cfg, ev)


def status(cfg: dict) -> dict:
    """The TODAY tile for the exam — state-aware, links to the exam page."""
    e = exam_view(cfg)
    if e["empty"]:
        sub, done = "no studied sections yet", False
    elif e["state"] == "reviewed":
        sub, done = f"scored {e['got']}/{e['total']} ({e['score_pct']}%) · {e['time_str']}", True
    elif e["state"] == "in_progress":
        sub, done = f"in progress · timer running", False
    else:
        kind = "binding · " if e["binding"] else ""
        sub, done = f"{kind}{e['total']} questions · timed", False
    return {
        "kind": "exam", "label": e["label"], "done": done, "sub": sub,
        "graded": e["graded"], "total": e["total"],
        "link": f"/track/{cfg['id']}/exam", "binding": e["binding"],
    }
