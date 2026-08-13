"""Parse the Beurer scale export (the weight-log raw note) into a clean
time-series the dashboard charts.

Re-run this whenever new scale data is pasted into the weight-log note:
    python3 import_bodycomp.py

Source : raw/notes/2026-06-03 Cut progression (weight log).md  (CSV, DD/MM/YYYY, ';')
Output : data/body-comp.json

We keep the 2026 cut window (from 25 Jan 2026) for the recomp story, one point
per day (first reading that has full body-composition data), all four series:
weight (kg), body fat (%), muscle (%), water (%).
"""
from config import DASHBOARD_DATA
from __future__ import annotations

import json
import re
from datetime import date
from pathlib import Path

VAULT = Path(DASHBOARD_DATA)
SRC = VAULT / "raw/notes/2026-06-03 Cut progression (weight log).md"
OUT = VAULT / "data/body-comp.json"

# Recomp window: the 2026 cut (matches the infographic, extended to latest data).
WINDOW_START = date(2026, 1, 25)

ROW = re.compile(
    r"^(\d{2})/(\d{2})/(\d{4});[\d:]+;"      # date ; time
    r"([\d.]+);([\d.]+);"                      # kg ; BMI
    r"([\d.]*);([\d.]*);([\d.]*);"             # bodyfat ; water ; muscle
)


def parse() -> list[dict]:
    by_day: dict[str, dict] = {}
    for line in SRC.read_text(encoding="utf-8", errors="replace").splitlines():
        m = ROW.match(line.strip())
        if not m:
            continue
        dd, mm, yyyy, kg, _bmi, bf, water, muscle = m.groups()
        # need full composition (bodyfat/water/muscle present and non-zero)
        if not (bf and water and muscle) or float(bf) == 0:
            continue
        d = date(int(yyyy), int(mm), int(dd))
        if d < WINDOW_START:
            continue
        iso = d.isoformat()
        if iso in by_day:        # keep first full reading of the day
            continue
        by_day[iso] = {
            "date": iso,
            "weight": float(kg),
            "bodyfat": float(bf),
            "water": float(water),
            "muscle": float(muscle),
        }
    return [by_day[k] for k in sorted(by_day)]


def main() -> None:
    series = parse()
    first, last = series[0], series[-1]
    payload = {
        "updated": date.today().isoformat(),
        "source": "Beurer scale export (weight-log note)",
        "window_start": WINDOW_START.isoformat(),
        "summary": {
            "start_date": first["date"],
            "current_date": last["date"],
            "weight": {"start": first["weight"], "current": last["weight"],
                       "delta": round(last["weight"] - first["weight"], 1)},
            "bodyfat": {"start": first["bodyfat"], "current": last["bodyfat"],
                        "delta": round(last["bodyfat"] - first["bodyfat"], 1)},
            "muscle": {"start": first["muscle"], "current": last["muscle"],
                       "delta": round(last["muscle"] - first["muscle"], 1)},
            "water": {"start": first["water"], "current": last["water"],
                      "delta": round(last["water"] - first["water"], 1)},
            "goal": 82.0,
        },
        "series": series,
    }
    OUT.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    s = payload["summary"]
    print(f"{len(series)} points {s['start_date']} -> {s['current_date']}")
    print(f"weight {s['weight']['start']} -> {s['weight']['current']} "
          f"({s['weight']['delta']:+} kg)  bodyfat {s['bodyfat']['delta']:+}%  "
          f"muscle {s['muscle']['delta']:+}%  water {s['water']['delta']:+}%")


if __name__ == "__main__":
    main()
