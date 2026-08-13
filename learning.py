"""The learning model — works from day one, gets more useful as data accumulates.

Four layers, computed live from the `attempts` history + the `coverage_log`:
  1. mastery  M  — % of the exam scope you can reliably do (coverage × demonstrated accuracy)
  2. rate        — smoothed slope of M over time (%/week), trailing-window linear
                   regression (dip-tolerant: one bad day doesn't flip it)
  3. projection  — extrapolate to the target → estimated "exam-ready" date
  4. pacing      — required rate vs actual, and the cushion vs the real deadline

The honest truth the model encodes: progress toward 80% is driven mainly by
COVERING new chapters, not just acing the current one — so it tracks coverage
over time (coverage_log) and only projects once there's real coverage velocity.
Until then it says "calibrating" instead of printing a nonsense date.
"""
from config import DASHBOARD_DATA
from __future__ import annotations

import json
from collections import defaultdict
from datetime import date, datetime
from pathlib import Path

import db

VAULT = Path(DASHBOARD_DATA)

# Per topic: m_i = fraction_covered · (COVERAGE_CREDIT + PERF_WEIGHT · accuracy)
# A done chapter has fraction 1; the active chapter's fraction = its in-chapter
# progress (exercises done / total). So mastery moves day-to-day within a chapter.
COVERAGE_CREDIT = 0.60   # completing/covering a topic is worth this much
PERF_WEIGHT = 0.40       # demonstrated drill accuracy adds the rest
PRECALC = 13
MIN_DONE_TO_PROJECT = 2  # need a couple completed chapters before projecting
POSITION = "data/position.json"


def _load(rel: str) -> dict:
    with (VAULT / rel).open(encoding="utf-8") as f:
        return json.load(f)


def _topics(track_cfg: dict) -> list[dict]:
    return list(_load(track_cfg["progress_source"])["topics"].values())


def _topic_items(track_cfg: dict) -> list[tuple[str, dict]]:
    return list(_load(track_cfg["progress_source"])["topics"].items())


def _done_now(track_cfg: dict) -> int:
    return sum(1 for t in _topics(track_cfg) if t.get("done"))


def _done_keys_asof(track_cfg: dict, track: str, day: str | None) -> set[str]:
    """WHICH topics were done as of `day` — not how many. Returning a count forces
    the caller to treat the done set as a prefix of the topic list, which silently
    credits the wrong topic's weight and accuracy the moment anything is completed
    out of order (e.g. Stochastik, which has no prerequisites)."""
    items = _topic_items(track_cfg)
    if day is None:
        return {k for k, t in items if t.get("done")}
    seen = [h for h in db.coverage_history(track) if h["day"] <= day]
    if not seen:
        return {k for k, t in items if t.get("done")}
    row = seen[-1]
    if row.get("done_keys"):
        return set(json.loads(row["done_keys"]))
    # Rows written before done_keys existed: reconstruct as a prefix. Correct for
    # all pre-2026-08-05 history, which was completed strictly in book order.
    return {k for k, _ in items[: row["done_count"]]}


def _active_fraction(position_key: str) -> float:
    """In-chapter progress of the active chapter (exercises done / total), 0..1.
    Defaults to 0.5 (mid-chapter) if no position is recorded."""
    try:
        pos = _load(POSITION).get(position_key)
    except FileNotFoundError:
        pos = None
    if not pos or not pos.get("exercises_total"):
        return 0.5
    return max(0.0, min(1.0, pos["exercises_done"] / pos["exercises_total"]))


def _chapter_ex_counts(track_cfg: dict) -> dict[int, int]:
    """{chapter_number: exercise_count} from the track's pool. Only the precalc
    chapters are pooled (1..13); calc + own-resource topics have no pool yet."""
    pool_path = track_cfg.get("pool")
    if not pool_path:
        return {}
    try:
        pool = _load(pool_path)
    except FileNotFoundError:
        return {}
    counts: dict[int, int] = defaultdict(int)
    for e in pool.get("exercises", []):
        try:
            counts[int(e["chapter"])] += 1
        except (KeyError, ValueError, TypeError):
            pass
    return dict(counts)


def _norm_to_mean(d: dict[int, float]) -> dict[int, float]:
    """Scale a {chapter: value} map so values are centred on 1.0 (value / mean)."""
    if not d:
        return {}
    m = sum(d.values()) / len(d)
    return {k: v / m for k, v in d.items()} if m else {}


def _topic_weights(track_cfg: dict) -> list[float]:
    """Per-topic mastery weight, aligned to topic order, centred on ~1.0. A precalc
    chapter's weight blends two size signals equally: its **page span** (content
    breadth, from the TOC) and its **exercise count** (practice volume, from the pool),
    each normalised to its own mean. So a long reading-heavy chapter and a short
    exercise-dense one both score by real size, not flat 1/21 — and an anomaly in one
    signal (e.g. Ch.3: 22 pages but few exercises) is damped by the other. Topics with
    no data (calc, own-resource blocks) get the neutral weight 1.0 until their own
    pools + page maps exist."""
    topics = _topics(track_cfg)
    ex = {k: float(v) for k, v in _chapter_ex_counts(track_cfg).items()}
    pages = {int(k): float(v) for k, v in (track_cfg.get("chapter_pages") or {}).items()}
    if not ex and not pages:
        return [1.0] * len(topics)
    nex, npg = _norm_to_mean(ex), _norm_to_mean(pages)
    blend: dict[int, float] = {}
    for c in set(nex) | set(npg):
        parts = [x for x in (nex.get(c), npg.get(c)) if x is not None]
        blend[c] = sum(parts) / len(parts) if parts else 1.0
    # keyed on each topic's own chapter number, never on its list position
    return [blend.get(t.get("chapter"), 1.0) for t in topics]


def _chapter_accuracy(track: str, upto_day: str | None) -> dict[int, float]:
    got, tot = defaultdict(int), defaultdict(int)
    for a in db.attempts_history(track):
        if upto_day and a["day"] > upto_day:
            continue
        ch = a.get("chapter")
        if ch is None:
            continue
        tot[ch] += 1
        got[ch] += a["result"] == "got"
    return {ch: got[ch] / tot[ch] for ch in tot}


# Evidence gate for calling a topic *demonstrated* rather than merely ticked.
# Deliberately a flat, head-computable rule rather than a confidence bound: at
# these sample sizes both are statistically noisy, so legibility wins — he can
# predict whether a topic will light up, and a bad day never silently un-lights
# one. Revisit once any topic reaches n >= 20, where a real interval separates
# adjacent ability bands.
GATE_N = 4
GATE_ACC = 0.75


def chapter_evidence(track_cfg: dict) -> dict[int, dict]:
    """Per chapter: how much has the EXAM actually sampled it, and how did it go?

    `attempts` is written only by exams.py — it is exam questions, nothing else.
    It does not see book exercises worked on paper, which is where most of the
    real work happens and which the chapter tick already records. So this is a
    map of *assessment coverage*, not of effort: a chapter with no attempts has
    not come up in an exam yet, which says nothing about whether it was studied.

    That distinction is the point. Chapters that are finished but never examined
    are the blind spots in exam prep, and chapters the exam has sampled and gone
    badly on are the real weak points. Both are actionable; neither is a doubt
    about whether the work was done.

    Keyed on chapter rather than section: every attempt carries a chapter, but only
    ~65% carry a section label that matches the pool (the generator has been
    inventing its own), so a section-level gate would silently drop a third of the
    evidence."""
    got, tot = defaultdict(int), defaultdict(int)
    for a in db.attempts_history(track_cfg["id"]):
        ch = a.get("chapter")
        if ch is None:
            continue
        tot[ch] += 1
        got[ch] += a["result"] == "got"
    out = {}
    for _key, t in _topic_items(track_cfg):
        ch = t.get("chapter")
        if ch is None:
            continue
        n, g = tot.get(ch, 0), got.get(ch, 0)
        acc = g / n if n else None
        if not t.get("done"):
            state = "open"
        elif n == 0:
            state = "unexamined"          # studied, but no exam has sampled it yet
        elif n >= GATE_N and acc >= GATE_ACC:
            state = "confirmed"           # the exam has sampled it and it held up
        else:
            state = "shaky"               # the exam has sampled it and it did not
        out[ch] = {"n": n, "got": g, "acc": acc, "state": state,
                   "done": bool(t.get("done"))}
    return out


def mastery(track_cfg: dict, upto_day: str | None = None) -> float:
    """M ∈ [0,1] over the whole exam scope, weighted by chapter size.
    m_i = fraction_covered · (COVERAGE_CREDIT + PERF_WEIGHT · accuracy), and each
    chapter contributes in proportion to its exercise count (weight wᵢ), so
    M = Σ wᵢ·m_i / Σ wᵢ. Completed chapters have fraction 1; the active chapter uses
    its in-chapter progress; unreached topics contribute 0 to the numerator but still
    count their weight in the denominator (so unreached material drags M down by size)."""
    items = _topic_items(track_cfg)
    if not items:
        return 0.0
    track = track_cfg["id"]
    pos_key = track_cfg.get("foundation_source", track)  # ETH reads math's position
    done_keys = _done_keys_asof(track_cfg, track, upto_day)
    acc = _chapter_accuracy(track, upto_day)
    frac_active = _active_fraction(pos_key)
    w = _topic_weights(track_cfg)
    den = sum(w) or 1.0
    num = 0.0
    active = None
    for i, (key, t) in enumerate(items):
        a = acc.get(t.get("chapter"), 0.0)             # by identity, not position
        if key in done_keys:                           # completed topics: fraction 1
            num += w[i] * (COVERAGE_CREDIT + PERF_WEIGHT * a)
        elif active is None:
            active = (i, a)
    if active is not None:                             # the active topic, scaled
        i, a = active
        num += w[i] * frac_active * (COVERAGE_CREDIT + PERF_WEIGHT * a)
    return num / den


def current_mastery(track_cfg: dict) -> float:
    """Current overall mastery, 0..1 — used by the home-card gauges."""
    return mastery(track_cfg, None)


def _series(track_cfg: dict) -> list[tuple[str, float]]:
    track = track_cfg["id"]
    days = {a["day"] for a in db.attempts_history(track)}
    days |= {h["day"] for h in db.coverage_history(track)}
    days.add(date.today().isoformat())
    return [(d, round(100 * mastery(track_cfg, upto_day=d), 1)) for d in sorted(days)]


def _slope_per_week(series: list[tuple[str, float]]) -> float | None:
    pts = [(datetime.fromisoformat(d).toordinal(), y) for d, y in series]
    if len(pts) < 2:
        return None
    x0 = pts[0][0]
    xs = [p[0] - x0 for p in pts]
    ys = [p[1] for p in pts]
    if max(xs) == 0:
        return None
    n = len(xs)
    mx, my = sum(xs) / n, sum(ys) / n
    denom = sum((x - mx) ** 2 for x in xs)
    if denom == 0:
        return None
    return (sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / denom) * 7


def summary(track_cfg: dict) -> dict:
    # record today's coverage so the curve can reflect chapters getting completed
    track = track_cfg["id"]
    done_now = _done_now(track_cfg)
    db.log_coverage(track, date.today().isoformat(), done_now,
                    [k for k, t in _topic_items(track_cfg) if t.get("done")])

    series = _series(track_cfg)
    M = series[-1][1]
    target = 100 * track_cfg.get("target_mastery", 0.80)
    n_days = len(series)
    total_topics = len(_topics(track_cfg))
    rate = _slope_per_week(series)

    out = {
        "mastery": M, "target": target,
        "series": {"labels": [d for d, _ in series], "values": [y for _, y in series]},
        "n_days": n_days, "done_topics": done_now, "total_topics": total_topics,
        "rate": None, "rate_label": None, "status": "calibrating",
        "projection": None, "pacing": None, "confidence": _confidence(n_days),
    }

    if rate is not None:
        out["rate"] = round(rate, 2)
        out["rate_label"] = _rate_label(rate)
        out["status"] = "learning" if rate > 0.05 else ("flat" if rate >= -0.05 else "dip")

    # Projection + pacing only once there's real coverage velocity to extrapolate.
    can_project = (rate and rate > 0.05 and done_now >= MIN_DONE_TO_PROJECT and M < target)
    if can_project:
        weeks = (target - M) / rate
        ready = date.fromordinal(date.today().toordinal() + int(weeks * 7))
        out["projection"] = {"weeks": round(weeks, 1), "date": ready.isoformat()}
        exam = track_cfg.get("exam_date")
        if exam:
            exam_d = date.fromisoformat(exam)
            weeks_left = (exam_d.toordinal() - date.today().toordinal()) / 7
            cushion = (exam_d.toordinal() - ready.toordinal()) / 7
            v_req = (target - M) / weeks_left if weeks_left > 0 else None
            out["pacing"] = {
                "exam_date": exam, "exam_label": track_cfg.get("exam_label", ""),
                "weeks_left": round(weeks_left, 1),
                "required_rate": round(v_req, 2) if v_req else None,
                "cushion_weeks": round(cushion, 1),
                "verdict": _verdict(cushion, rate, v_req),
            }
    else:
        out["note"] = _calibrating_note(n_days, done_now)

    write_snapshot(track_cfg, out)  # keep the synced, readable digest current
    return out


PERFORMANCE = "data/performance.json"


def write_snapshot(track_cfg: dict, s: dict) -> None:
    """Write a readable, Dropbox-synced performance snapshot to the vault.
    Raw per-attempt history lives in data/attempts.jsonl; this is the digest."""
    track = track_cfg["id"]
    got = miss = 0
    per_ch: dict[int, dict] = {}
    for a in db.attempts_history(track):
        ch = a.get("chapter")
        per_ch.setdefault(ch, {"got": 0, "missed": 0})
        if a["result"] == "got":
            got += 1; per_ch[ch]["got"] += 1
        else:
            miss += 1; per_ch[ch]["missed"] += 1
    total = got + miss
    per_topic = {
        f"Ch.{ch}": {
            "got": v["got"], "total": v["got"] + v["missed"],
            "accuracy": round(v["got"] / (v["got"] + v["missed"]), 2) if (v["got"] + v["missed"]) else None,
        }
        for ch, v in sorted(per_ch.items(), key=lambda kv: (kv[0] is None, kv[0]))
    }
    payload = {
        "updated": datetime.now().isoformat(timespec="seconds"),
        "track": track,
        "mastery_pct": s["mastery"],
        "rate_per_week": s["rate"],
        "status": s["status"],
        "confidence": s["confidence"],
        "projection": s.get("projection"),
        "pacing": s.get("pacing"),
        "totals": {
            "attempts": total, "got": got, "missed": miss,
            "accuracy": round(got / total, 2) if total else None,
            "drill_days": s["n_days"], "chapters_done": s["done_topics"],
        },
        "per_topic": per_topic,
        "weak_spots": db.weak_spots(track),
        "mastery_curve": [
            {"day": d, "mastery_pct": v}
            for d, v in zip(s["series"]["labels"], s["series"]["values"])
        ],
    }
    try:
        (VAULT / PERFORMANCE).write_text(json.dumps(payload, indent=2), encoding="utf-8")
    except OSError:
        pass


def _confidence(n: int) -> str:
    return "calibrating" if n < 3 else "rough" if n < 7 else "firming up" if n < 21 else "solid"


def _rate_label(rate: float) -> str:
    if rate > 0.05:
        return "climbing"
    if rate >= -0.05:
        return "flat"
    return "dip — recover next week and it climbs back"


def _calibrating_note(n_days: int, done: int) -> str:
    if done < MIN_DONE_TO_PROJECT:
        return (f"calibrating — mastery is tracked, but a projection needs a couple of "
                f"completed chapters first (you've finished {done}). Practice + tick chapters "
                f"solid and the rate, projection and pacing unlock.")
    return f"calibrating — {n_days} day{'s' if n_days != 1 else ''} of data; the rate sharpens with a few more."


def _verdict(cushion: float, rate: float, v_req: float | None) -> str:
    if v_req is None:
        return "calibrating"
    if cushion >= 6:
        return f"on pace — ~{cushion:.0f} weeks cushion (dips are cheap right now)"
    if cushion >= 0:
        return f"on pace, tight — ~{cushion:.0f} weeks cushion"
    if cushion >= -26:
        return f"behind — ~{abs(cushion):.0f} weeks late at this pace; need ~{v_req:.1f}%/wk (you're at {rate:.1f})"
    return (f"well behind — at this pace you won't be ready in time; "
            f"coverage has to accelerate (need ~{v_req:.1f}%/wk, you're at {rate:.1f})")
