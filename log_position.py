#!/usr/bin/env python3
"""Log where you are in the active math chapter, building a real exercises/day curve.

Usage:
  python3 ~/personal-dashboard/log_position.py 45            # today, Ch stays the same, 45 exercises done
  python3 ~/personal-dashboard/log_position.py 3 --chapter 2 # moved to Ch.2, 3 exercises in
  python3 ~/personal-dashboard/log_position.py --rate        # just print the curve + rate, log nothing

Appends a dated row to data/position-history.jsonl and updates data/position.json
(the snapshot the dashboard reads). One entry per day — re-running same day overwrites it.
"""
from config import DASHBOARD_DATA
import json, sys
from pathlib import Path
from datetime import date

V = Path(DASHBOARD_DATA)
POS = V/"data/position.json"
HIST = V/"data/position-history.jsonl"
TOTALS = {1:46,2:29,3:24,4:52,5:34,6:46,7:40,8:21,9:39,10:48,11:16,12:14,13:42}

def load_hist():
    if not HIST.exists(): return []
    return [json.loads(l) for l in HIST.read_text().splitlines() if l.strip()]

def show_rate(rows):
    rows = sorted(rows, key=lambda r: r["date"])
    if len(rows) < 2:
        print("need ≥2 points for a rate"); return
    print("=== exercise curve ===")
    for r in rows:
        print(f"  {r['date']}  Ch.{r['chapter']}  {r['exercises_done']}/{r.get('exercises_total','?')}")
    # cumulative across chapters: count completed-chapter exercises + current
    def cum(r):
        return sum(TOTALS.get(c,0) for c in range(1, r["chapter"])) + r["exercises_done"]
    first, last = rows[0], rows[-1]
    d0 = date.fromisoformat(first["date"]); d1 = date.fromisoformat(last["date"])
    days = (d1 - d0).days or 1
    ex = cum(last) - cum(first)
    print(f"\noverall: {ex} exercises / {days} days = {ex/days:.1f}/day")
    # last segment
    if len(rows) >= 2:
        p = rows[-2]
        dd = (d1 - date.fromisoformat(p["date"])).days or 1
        print(f"latest:  {cum(last)-cum(p)} ex / {dd} days = {(cum(last)-cum(p))/dd:.1f}/day")

def main():
    args = sys.argv[1:]
    rows = load_hist()
    if "--rate" in args or not args:
        show_rate(rows); return
    done = int(args[0])
    chapter = json.load(open(POS))["math"]["chapter"]
    if "--chapter" in args:
        chapter = int(args[args.index("--chapter")+1])
    total = TOTALS.get(chapter, 46)
    today = date.today().isoformat()
    rows = [r for r in rows if r["date"] != today]  # overwrite today
    rows.append({"date":today,"chapter":chapter,"exercises_done":done,"exercises_total":total,"source":"logged"})
    rows.sort(key=lambda r: r["date"])
    HIST.write_text("\n".join(json.dumps(r) for r in rows)+"\n")
    pos = json.load(open(POS)); pos["math"]={"chapter":chapter,"exercises_done":done,"exercises_total":total,
        "_note":pos["math"].get("_note","")}
    json.dump(pos, open(POS,"w"), indent=2)
    print(f"logged {today}: Ch.{chapter} {done}/{total}\n")
    show_rate(rows)

if __name__ == "__main__":
    main()
