"""Study-time tracking: week-by-week hours invested, and estimate-vs-actual per
chapter (how long a topic *should* take to learn vs how long it actually took).

- Sessions are logged via db.log_study (see the /study-time page).
- Per-chapter ESTIMATES live in data/study-estimates.json (minutes), tunable by hand.
  Math is seeded from the precalc pool's exercise counts x MIN_PER_EX so there's a
  baseline on day one; actuals then calibrate it (the ratio tells you your real pace).
"""
from config import DASHBOARD_DATA
from __future__ import annotations
import json
from pathlib import Path

import db
import tracks

VAULT = Path(DASHBOARD_DATA)
ESTIMATES = VAULT / "data/study-estimates.json"
MIN_PER_EX = 12          # baseline minutes per pool exercise (read theory + practice)


def _chapter_names(track: str) -> dict[int, str]:
    cfg = tracks.load_track(track)
    if not cfg or not cfg.get("progress_source"):
        return {}
    try:
        prog = json.loads((VAULT / cfg["progress_source"]).read_text())
    except (OSError, ValueError):
        return {}
    return {i + 1: n.replace("**", "").strip() for i, n in enumerate(prog.get("topics", {}))}


def _seed_math() -> dict[str, int]:
    """Baseline math estimates (minutes/chapter) from precalc exercise counts."""
    try:
        ex = json.loads((VAULT / "data/precalc-pool.json").read_text())["exercises"]
    except (OSError, ValueError):
        return {}
    counts: dict[int, int] = {}
    for e in ex:
        counts[e["chapter"]] = counts.get(e["chapter"], 0) + 1
    return {str(ch): n * MIN_PER_EX for ch, n in counts.items()}


def _load_estimates() -> dict:
    if ESTIMATES.exists():
        try:
            return json.loads(ESTIMATES.read_text())
        except ValueError:
            pass
    seeded = {"math": _seed_math()}
    ESTIMATES.write_text(json.dumps(seeded, indent=2))
    return seeded


def estimate_vs_actual(track: str) -> dict:
    """Per-chapter estimate vs actual logged minutes, + totals and your pace ratio."""
    est = _load_estimates().get(track, {})
    actual = db.study_minutes_by_chapter(track)
    names = _chapter_names(track)
    chapters = sorted({int(k) for k in est} | set(actual))
    rows = []
    for ch in chapters:
        e = int(est.get(str(ch), 0))
        a = int(actual.get(ch, 0))
        ratio = round(a / e, 2) if e and a else None
        status = ("not started" if a == 0 else
                  "under" if (e and a < e * 0.9) else
                  "over" if (e and a > e * 1.1) else "on track")
        rows.append({"chapter": ch, "name": names.get(ch, f"Ch.{ch}"),
                     "est_min": e, "act_min": a,
                     "est_h": round(e / 60, 1), "act_h": round(a / 60, 1),
                     "ratio": ratio, "status": status})
    tot_e = sum(r["est_min"] for r in rows)
    tot_a = sum(r["act_min"] for r in rows)
    # pace over chapters that have both an estimate and real time logged
    paced = [(r["est_min"], r["act_min"]) for r in rows if r["est_min"] and r["act_min"]]
    pace = round(sum(a for _, a in paced) / sum(e for e, _ in paced), 2) if paced else None
    return {"rows": rows, "tot_est_h": round(tot_e / 60, 1), "tot_act_h": round(tot_a / 60, 1),
            "pace": pace}


def weekly() -> dict:
    """All-track weekly investment (hours), with a running cumulative total."""
    wk = db.study_weekly()
    out, cum = [], 0
    for w in wk:
        cum += w["minutes"]
        out.append({"week": w["week"], "hours": round(w["minutes"] / 60, 1),
                    "cum_hours": round(cum / 60, 1)})
    avg = round(sum(w["hours"] for w in out) / len(out), 1) if out else 0.0
    return {"weeks": out, "avg": avg, "total_h": round(cum / 60, 1)}


WEEKLY_GOAL_DEFAULT = 15    # hours/week stretch target (green)

# The traffic-light band (weekly-equivalent hours): red < 10, yellow 10–15, green ≥ 15.
# Driven by the rolling 7-day pace, so it reflects the last days' rate rather than
# resetting every Monday. Daily target for green = 15/7 ≈ 2.14 h/day.
BAND_RED, BAND_YELLOW, BAND_GREEN = 10.0, 12.0, 15.0
DAILY_TARGET = BAND_GREEN / 7        # 2.14 h/day keeps you green


def _band(h: float) -> str:
    if h >= BAND_GREEN:
        return "green"
    if h >= BAND_RED:
        return "yellow"
    return "red"


def pace_status() -> dict:
    """Rolling last-7-days pace vs the 10/12/15 band — the true window, never reset by
    the calendar (Monday is not a clean slate). Last 7 days of hours, coloured, plus the
    daily rate against the 2.14 h/day (15/7) that holds green."""
    from datetime import date, timedelta
    today = date.today()
    rows = db.study_sessions_range((today - timedelta(days=6)).isoformat(), today.isoformat())
    h = sum(r["minutes"] for r in rows) / 60
    band = _band(h)
    return {
        "roll7_h": round(h, 1), "band": band,
        "per_day": round(h / 7, 2), "daily_target": round(DAILY_TARGET, 2),
        "red_at": BAND_RED, "yellow_at": BAND_YELLOW, "green_at": BAND_GREEN,
        "to_green_h": round(max(0.0, BAND_GREEN - h), 1),
        "to_yellow_h": round(max(0.0, BAND_RED - h), 1),
        "on_track": band == "green",
    }


def weekly_goal() -> float:
    return float(_load_estimates().get("weekly_goal_h", WEEKLY_GOAL_DEFAULT))


def set_weekly_goal(hours: float) -> None:
    est = _load_estimates()
    est["weekly_goal_h"] = round(float(hours), 1)
    ESTIMATES.write_text(json.dumps(est, indent=2))


# Domain colour mapping for clocked time (owner, 2026-08-06): every Exam-Prep
# subject wears Math's colour for now, by his instruction. The colour answers
# "what was I working on", so it keys on the skill DOMAIN, not the track.
TRACK_DOMAIN = {
    "math": "math", "physics": "math", "chemistry": "math", "biology": "math",
    "history": "math", "geography": "math", "german": "math", "english": "math",
    "informatik1": "software", "informatik2": "software",
    "arduino": "electronics", "electronics": "electronics",
    "mandarin": "mandarin", "building": "building",
    "gym": "physical", "physical": "physical",
}


def week_blocks() -> dict:
    """Current week (Mon–Sun): each day's study sessions as time blocks, plus the
    week total against the weekly hours goal — for the home-page graph."""
    from datetime import date, timedelta
    today = date.today()
    monday = today - timedelta(days=today.weekday())
    days = [monday + timedelta(days=i) for i in range(7)]
    rows = db.study_sessions_range(days[0].isoformat(), days[-1].isoformat())
    by_day: dict[str, list] = {d.isoformat(): [] for d in days}
    for r in rows:
        by_day.setdefault(r["day"], []).append(r)
    out = []
    for d in days:
        ss = by_day.get(d.isoformat(), [])
        tot = sum(s["minutes"] for s in ss)
        dh = tot / 60
        # per-day colour vs the 2.14 h/day (green) target; 1.43 h/day = the 10h floor pace
        dband = ("none" if tot == 0 else "green" if dh >= DAILY_TARGET
                 else "yellow" if dh >= BAND_RED / 7 else "red")
        out.append({"date": d.isoformat(), "dow": d.strftime("%a"), "dom": d.day,
                    "is_today": d == today, "total_min": tot, "hours": round(dh, 1),
                    "band": dband,
                    "blocks": [{"min": s["minutes"], "track": s["track"],
                                "dmn": TRACK_DOMAIN.get(s["track"], "other")} for s in ss]})
    total_min = sum(d["total_min"] for d in out)
    goal = weekly_goal()
    # bar scaling reference: tallest day, but at least a sensible daily slice of the goal
    max_min = max([d["total_min"] for d in out] + [int(goal * 60 / 5)] + [60])
    all_weeks = db.study_weekly()
    n_weeks = len(all_weeks)
    avg_h = round(sum(w["minutes"] for w in all_weeks) / 60 / n_weeks, 1) if n_weeks else 0.0
    return {"days": out, "total_h": round(total_min / 60, 1), "goal_h": goal,
            "pct": round(min(100, 100 * (total_min / 60) / goal)) if goal else 0,
            "remaining_h": round(max(0, goal - total_min / 60), 1), "max_min": max_min,
            "n_weeks": n_weeks, "avg_h": avg_h}


def clock_state() -> dict | None:
    """The running stopwatch, if clocked in: track, start, and elapsed minutes so far."""
    from datetime import datetime
    c = db.get_clock()
    if not c:
        return None
    start = datetime.fromisoformat(c["start_ts"])
    elapsed = int((datetime.now() - start).total_seconds() // 60)
    return {**c, "start_ts": c["start_ts"], "elapsed_min": max(0, elapsed),
            "start_hhmm": start.strftime("%H:%M")}


PLAN = VAULT / "data/study-plan.json"


def roadmap() -> dict:
    """The frontloaded TP1 plan as a live roadmap: total logged hours 'burn down' the
    ordered blocks, and each block's finish is projected at the current pace (actual
    avg h/wk once there's data, else the weekly target). Answers 'by when am I done
    with what' and updates itself as sessions are logged."""
    from datetime import date, timedelta
    try:
        plan = json.loads(PLAN.read_text())
    except (OSError, ValueError):
        return {}
    logged_h = db.study_total_minutes() / 60
    wk = weekly()
    pace = wk["avg"] if (wk["weeks"] and len(wk["weeks"]) >= 2 and wk["avg"] > 0) else plan["weekly_target_h"]
    pace_src = "your avg" if (len(wk["weeks"]) >= 2 and wk["avg"] > 0) else "target"
    today = date.today()
    rows, cum = [], 0.0
    for b in plan["blocks"]:
        start_cum, cum = cum, cum + b["hours"]
        if logged_h >= cum:
            status, pct = "done", 100
        elif logged_h > start_cum:
            status, pct = "active", round(100 * (logged_h - start_cum) / b["hours"])
        else:
            status, pct = "upcoming", 0
        weeks_to_end = max(0.0, cum - logged_h) / pace if pace else None
        proj = (today + timedelta(weeks=weeks_to_end)) if weeks_to_end is not None else None
        rows.append({**b, "cum_h": round(cum, 0), "status": status, "pct": pct,
                     "proj_date": proj.strftime("%d %b %Y") if proj else "—",
                     "proj_iso": proj.isoformat() if proj else None})
    tp1 = next((e for e in plan["exams"] if e["date"].startswith("2027-02")), None)
    tp1_ready_iso = rows[-1]["proj_iso"] if rows else None      # last TP1 block (geography)
    buffer_days = None
    if tp1 and tp1_ready_iso:
        buffer_days = (date.fromisoformat(tp1["date"]) - date.fromisoformat(tp1_ready_iso)).days
    return {"rows": rows, "total_h": round(cum, 0), "logged_h": round(logged_h, 1),
            "pace": pace, "pace_src": pace_src, "exams": plan["exams"],
            "tp1_date": tp1["date"] if tp1 else None, "tp1_ready": rows[-1]["proj_date"] if rows else None,
            "tp1_buffer_weeks": round(buffer_days / 7, 1) if buffer_days is not None else None}


def overview() -> dict:
    return {"weekly": weekly(),
            "math": estimate_vs_actual("math"),
            "recent": db.study_recent(12),
            "clock": clock_state(),
            "week": week_blocks(),
            "pace": pace_status(),
            "roadmap": roadmap(),
            "goal_h": weekly_goal(),
            "total_h": round(db.study_total_minutes() / 60, 1)}
