"""The daily focus note — the local LLM reads the week and writes 2–3 sentences.

Owner's spec (2026-08-06): a small box above Clock in that says what the focus
of the past few days has been and names the general direction — a math spree,
weight moving, a build push — "doesnt mention the todo but just general
directions and trends." So the gatherer never reads todos, bills or deadlines:
it sees study minutes by track, the weight trend, debt movement, dashboard
commits, and the physical log. Trends in, tasks out.

The note regenerates lazily: the home route serves whatever is cached and, if
the cache is not today's, kicks one background regeneration. A failed LLM call
leaves the old note in place — a stale note beats a blocked page.
"""
from config import DASHBOARD_DATA
from __future__ import annotations

import json
import sqlite3
import subprocess
import threading
from datetime import date, timedelta
from pathlib import Path

BASE = Path(__file__).parent
STORE = BASE / "data" / "focus-note.json"
VAULT = Path(DASHBOARD_DATA)

_lock = threading.Lock()
_running = False


def _signals() -> list[str]:
    """Facts from the last seven days. Bullet strings, no editorial."""
    out = []
    since = (date.today() - timedelta(days=7)).isoformat()

    # study minutes by track
    try:
        c = sqlite3.connect(BASE / "dashboard.db")
        rows = c.execute(
            "select track, sum(minutes) from study_sessions where day >= ? "
            "group by track order by 2 desc", (since,)).fetchall()
        c.close()
        for track, mins in rows:
            if mins and mins >= 15:
                out.append(f"studied {track}: {mins/60:.1f} h this week")
        if not rows:
            out.append("no study sessions logged this week")
    except Exception:
        pass

    # weight trend: last reading vs ~7 days earlier
    try:
        bc = json.loads((VAULT / "data/body-comp.json").read_text())
        ser = bc["series"]
        labels, weight = ser["labels"], ser["weight"]
        if len(weight) >= 2:
            cur = weight[-1]
            prev = next((weight[i] for i in range(len(labels) - 1, -1, -1)
                         if labels[i] <= since), weight[0])
            total = bc["summary"]["weight"]["delta"]
            if abs(cur - prev) >= 0.2:
                out.append(f"weight {cur:.1f} kg ({cur - prev:+.1f} this week, {total:+.1f} overall)")
    except Exception:
        pass

    # debt movement, only if a history point landed in the window
    try:
        fin = json.loads((BASE / "data/finance.json").read_text())
        hist = fin.get("history", [])
        recent = [h for h in hist if h["date"] >= since]
        if recent and len(hist) >= 2:
            out.append(f"debt moved {hist[-1]['debt'] - recent[0]['debt']:+,.0f} CHF this week")
    except Exception:
        pass

    # build activity on the dashboard repo
    try:
        r = subprocess.run(
            ["git", "log", "--since=7 days ago", "--format=%s"],
            cwd=BASE, capture_output=True, text=True, timeout=5)
        subjects = [l for l in r.stdout.splitlines() if l.strip()]
        if len(subjects) >= 3:
            out.append(f"{len(subjects)} commits on the dashboard this week "
                       f"(latest: {subjects[0][:60]})")
    except Exception:
        pass

    # physical battery logged recently
    try:
        log = (VAULT / "data/physical-tests.jsonl").read_text().splitlines()
        if log:
            last = json.loads(log[-1])
            if last.get("day", "") >= since:
                out.append(f"physical test battery logged on {last['day']}")
    except Exception:
        pass

    return out


PROMPT = """You write one short daily note for the top of a personal dashboard.
The reader is the dashboard's owner. Below are plain facts about his last seven
days. Write 2–3 short sentences (at most 35 words) that name where the focus has been
and cheer the direction things are moving. Tone: motivating, fun, uplifting —
exclamation marks welcome, energy encouraged. But the energy must be EARNED by
the facts below: celebrate the specific numbers and the specific work, never
generic cheerleading ("you got this!", "keep it up!") that could sit above any
week. Rules: never mention to-do items, deadlines, appointments or money owed
as obligations; no instructions or advice; write numbers as digits exactly as
given; second person. If the week was quiet, be honest about it — warmly, as a
fresh start, not a scolding.

Facts:
{facts}

The note, nothing else:"""


def regenerate() -> dict | None:
    """One LLM call → today's note. Returns the stored dict or None on failure."""
    global _running
    facts = _signals()
    if not facts:
        return None
    try:
        import generate
        r = generate.LLM.chat.completions.create(
            model=generate.MODEL,
            messages=[{"role": "user",
                       "content": PROMPT.format(facts="\n".join(f"- {f}" for f in facts))}],
            temperature=0.7, max_tokens=140)
        text = (r.choices[0].message.content or "").strip().strip('"')
        if not text or len(text) > 400:
            return None
        note = {"date": date.today().isoformat(), "text": text}
        STORE.parent.mkdir(exist_ok=True)
        STORE.write_text(json.dumps(note, ensure_ascii=False, indent=1), encoding="utf-8")
        return note
    except Exception:
        return None
    finally:
        with _lock:
            _running = False


def get() -> dict | None:
    """The cached note, today's or stale (dated either way). Kicks a background
    regeneration when it is not today's — the page never waits on the LLM."""
    global _running
    note = None
    if STORE.exists():
        try:
            note = json.loads(STORE.read_text(encoding="utf-8"))
        except Exception:
            note = None
    if not note or note.get("date") != date.today().isoformat():
        with _lock:
            if not _running:
                _running = True
                threading.Thread(target=regenerate, daemon=True).start()
    return note
