"""Daily / biweekly test status — the practice-loop checkpoints.

A simple done / not-done tracker:
  - daily   : "done" only if it was marked today (resets each day)
  - biweekly: "done" if marked within the current period (period_days)

State lives in the vault at data/test-status.json. When Phase 1 builds the real
drill + exam, completing them calls mark_done() — the same state these tiles read.
"""
from config import DASHBOARD_DATA
from __future__ import annotations

import json
from datetime import date, timedelta
from pathlib import Path

VAULT = Path(DASHBOARD_DATA)
STATUS = VAULT / "data" / "test-status.json"

LABELS = {
    "daily": "Daily math test",
    "biweekly": "Biweekly big test",
}


def _load() -> dict:
    with STATUS.open(encoding="utf-8") as f:
        return json.load(f)


def _save(d: dict) -> None:
    STATUS.write_text(json.dumps(d, indent=2), encoding="utf-8")


def _parse(s: str | None) -> date | None:
    return date.fromisoformat(s) if s else None


def tile(kind: str) -> dict:
    d = _load().get(kind, {})
    last = _parse(d.get("last_done"))
    today = date.today()
    if kind == "daily":
        done = last == today
        sub = "done today" if done else "tap when you've done today's drill"
    else:
        period = d.get("period_days", 14)
        done = bool(last) and (today - last).days < period
        if done:
            due = last + timedelta(days=period)
            sub = f"done · next due in {(due - today).days} d"
        else:
            sub = "due now — sit the cumulative exam"
    return {"kind": kind, "label": LABELS.get(kind, kind), "done": done, "sub": sub}


def tiles() -> list[dict]:
    return [tile("daily"), tile("biweekly")]


def set_done(kind: str, done: bool) -> dict:
    d = _load()
    d.setdefault(kind, {})
    d[kind]["last_done"] = date.today().isoformat() if done else None
    _save(d)
    return tile(kind)


def toggle(kind: str) -> dict:
    d = _load()
    d.setdefault(kind, {})
    cur = tile(kind)["done"]
    d[kind]["last_done"] = None if cur else date.today().isoformat()
    _save(d)
    return tile(kind)
