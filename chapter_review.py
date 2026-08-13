"""On-demand chapter review tests — re-take any studied chapter, as often as you like.

Distinct from the weekly/biweekly exam (cumulative, summative — it moves the
weak-topic flags AND feeds the mastery model). A chapter review is FORMATIVE and
fully isolated:

  · scoped to ONE chapter (only that chapter's in-scope exercises)
  · freshly generated on every new take — new wording, never a memorised paper
  · flag-neutral AND mastery-neutral — grades are kept inside the cached set, never
    written to the `attempts` table, so grinding a review can't skew the flags,
    weak-spots, or the learning curve. Only the weekly/biweekly exam moves those.

Take it to check yourself before moving on, with zero cost to the signals.

Storage: the current set per (chapter, track) is cached in `exam_sets` under the
week-slot 'chrev-{ch}' (binding=0). Each problem carries its own result/verdict/
your_answer once graded, persisted back into the cached set — that is the entire
record (nothing reaches `attempts`). A retake overwrites the set with a fresh
nonce in the ids, so old grades simply stop matching.
"""
from config import DASHBOARD_DATA
from __future__ import annotations

import json
import time
from pathlib import Path

import db
import study
import generate

VAULT = Path(DASHBOARD_DATA)

REVIEW_N = 8   # per-chapter review size (capped to what the chapter actually has)


def _wk(ch: int) -> str:
    return f"chrev-{ch}"


def _chapter_pool(cfg: dict, ch: int) -> list[dict]:
    """In-scope exercises that belong to this chapter (reading-frontier respected)."""
    return [e for e in study.studied_pool(cfg) if e["chapter"] == ch]


def _topic_names(cfg: dict) -> list[str]:
    prog = study._load(VAULT / cfg["progress_source"])
    return list(prog.get("topics", {}).keys())


def _chapter_name(cfg: dict, ch: int) -> str:
    names = _topic_names(cfg)
    return names[ch - 1] if 0 < ch <= len(names) else f"Ch.{ch}"


def studied_chapters(cfg: dict) -> list[dict]:
    """Every chapter with in-scope exercises (done chapters + the read sections of the
    active one), summarised for the picker — newest study first."""
    by_ch: dict[int, list] = {}
    for e in study.studied_pool(cfg):
        by_ch.setdefault(e["chapter"], []).append(e)
    out = []
    for ch in sorted(by_ch, reverse=True):
        exs = by_ch[ch]
        cached = db.get_exam(_wk(ch), cfg["id"])
        out.append({
            "chapter": ch, "name": _chapter_name(cfg, ch),
            "n_sections": len({e["section"] for e in exs}), "n_ex": len(exs),
            "has_set": cached is not None,
        })
    return out


def _build(cfg: dict, ch: int) -> list[dict]:
    scoped = _chapter_pool(cfg, ch)
    if not scoped:
        return []
    n = min(REVIEW_N, max(4, len({e["section"] for e in scoped}) * 2))
    probs = generate.generate_or_fallback(
        scoped, n, prioritize=study.weak_sections(cfg), emphasize=study.weak_topics(cfg))
    nonce = format(int(time.time()), "x")[-6:]
    for i, p in enumerate(probs, 1):
        p["id"] = f"chrev_{ch}_{nonce}_{i}"
        for k in ("result", "verdict", "your_answer", "feedback"):
            p.pop(k, None)
    return probs


def _save(cfg: dict, ch: int, probs: list[dict]) -> None:
    db.save_exam(_wk(ch), cfg["id"], False, probs)


def _load(cfg: dict, ch: int) -> list[dict]:
    cached = db.get_exam(_wk(ch), cfg["id"])
    return cached[0] if cached else []


def get_or_build(cfg: dict, ch: int) -> list[dict]:
    cached = db.get_exam(_wk(ch), cfg["id"])
    if cached is not None:
        return cached[0]
    probs = _build(cfg, ch)
    _save(cfg, ch, probs)
    return probs


def retake(cfg: dict, ch: int) -> list[dict]:
    """Fresh set for the chapter — new questions, grades reset."""
    probs = _build(cfg, ch)
    _save(cfg, ch, probs)
    return probs


def view(cfg: dict, ch: int) -> dict:
    probs = get_or_build(cfg, ch)
    graded = sum(1 for p in probs if p.get("result"))
    got = sum(1 for p in probs if p.get("result") == "got")
    total = len(probs)
    return {
        "problems": probs, "chapter": ch, "name": _chapter_name(cfg, ch),
        "total": total, "graded": graded, "got": got,
        "complete": graded == total and total > 0, "empty": total == 0,
        "score_pct": round(100 * got / total) if total else 0,
    }


def _consolidate_if_complete(cfg: dict, ch: int, probs: list[dict]) -> None:
    """When every problem in the set is graded, let the review CONSOLIDATE flags
    (clear weak topics the student passed). Consolidate-only — never adds weak flags,
    never touches mastery; see study.apply_review_to_flags."""
    graded = [p for p in probs if p.get("result")]
    if not probs or len(graded) != len(probs):
        return
    got = {p["section"] for p in probs if p.get("result") == "got"}
    missed = {p["section"] for p in probs if p.get("result") == "missed"}
    study.apply_review_to_flags(cfg, got, missed, ch)


def grade(cfg: dict, ch: int, problem_id: str, user_answer: str) -> dict:
    """Grade a typed answer with the local LLM. The result lives only inside the
    cached set — nothing is written to `attempts`, so this never touches flags or
    mastery."""
    probs = _load(cfg, ch)
    p = next((x for x in probs if x["id"] == problem_id), None)
    if p is None:
        raise KeyError(problem_id)
    g = generate.grade_answer(p["text"], p.get("solution", ""), user_answer)
    p["your_answer"] = user_answer
    p["feedback"] = g["feedback"]
    p["verdict"] = g["verdict"]
    if g["verdict"] != "error":
        p["result"] = "got" if g["verdict"] == "correct" else "missed"
    # formative mistake-type log only (no `attempts` write — keeps reviews isolated
    # from flags/mastery; the mistakes store is separate analytics)
    db.record_mistake(cfg["id"], "chapter-review", problem_id, p.get("chapter"),
                      p.get("section"), g["verdict"], g.get("error_type", ""))
    _save(cfg, ch, probs)
    _consolidate_if_complete(cfg, ch, probs)
    return {**p}


def mark(cfg: dict, ch: int, problem_id: str, result: str) -> dict:
    """Manual self-grade fallback (got/missed). Same isolation — set-local only."""
    probs = _load(cfg, ch)
    p = next((x for x in probs if x["id"] == problem_id), None)
    if p is None:
        raise KeyError(problem_id)
    p["result"] = result
    p.setdefault("verdict", "correct" if result == "got" else "incorrect")
    _save(cfg, ch, probs)
    _consolidate_if_complete(cfg, ch, probs)
    return {**p}
