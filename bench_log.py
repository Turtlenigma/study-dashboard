"""Keep a durable record of model-harness results.

The harnesses (benchmark_model.py, quality_ab.py, the triage scorer) print to a
terminal and the numbers are gone the moment it scrolls. This appends them to
data/bench-history.json so runs stay comparable across model swaps.

    python3 bench_log.py record qwen36q3 --gen 10.4 --grade 0.6 --grade-acc 6/6 \
                                         --tricky 18/19 --tricky-s 0.5 --triage 92.3
    python3 bench_log.py show                  # the whole table, newest last
    python3 bench_log.py show --model qwen36q3
"""
from __future__ import annotations

import argparse
import json
from datetime import datetime
from pathlib import Path

HISTORY = Path("~/dashboard-data/data/bench-history.json")

FIELDS = [
    ("gen",       "generation s/call"),
    ("gen_sol",   "solutions present"),
    ("grade",     "grading s/call"),
    ("grade_acc", "grading accuracy"),
    ("tricky",    "tricky-set accuracy"),
    ("tricky_s",  "tricky-set s/call"),
    ("triage",    "triage routing pct"),   # no '%' — argparse %-formats help strings
    ("safety",    "safety gate"),
    ("vram_mb",   "VRAM MiB"),
]


def _load() -> list[dict]:
    if not HISTORY.exists():
        return []
    return json.loads(HISTORY.read_text())


def _save(rows: list[dict]) -> None:
    HISTORY.parent.mkdir(parents=True, exist_ok=True)
    HISTORY.write_text(json.dumps(rows, indent=1) + "\n")


def record(args) -> None:
    row = {"date": datetime.now().date().isoformat(), "model": args.model}
    for key, _ in FIELDS:
        v = getattr(args, key, None)
        if v is not None:
            row[key] = v
    if args.note:
        row["note"] = args.note
    rows = _load()
    rows.append(row)
    _save(rows)
    print(f"recorded {row['model']} ({row['date']}) -> {HISTORY}")
    show(argparse.Namespace(model=None))


def show(args) -> None:
    rows = _load()
    if args.model:
        rows = [r for r in rows if r["model"] == args.model]
    if not rows:
        print("no results recorded yet")
        return
    cols = ["date", "model"] + [k for k, _ in FIELDS if any(k in r for r in rows)]
    w = {c: max(len(c), max((len(str(r.get(c, "—"))) for r in rows), default=0)) for c in cols}
    print("  ".join(c.ljust(w[c]) for c in cols))
    print("  ".join("-" * w[c] for c in cols))
    for r in rows:
        print("  ".join(str(r.get(c, "—")).ljust(w[c]) for c in cols))
    notes = [(r["date"], r["model"], r["note"]) for r in rows if r.get("note")]
    if notes:
        print()
        for d, m, n in notes:
            print(f"  {d} {m}: {n}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    r = sub.add_parser("record", help="append one result row")
    r.add_argument("model")
    for key, help_ in FIELDS:
        r.add_argument(f"--{key.replace('_', '-')}", dest=key, help=help_)
    r.add_argument("--note")
    r.set_defaults(func=record)

    s = sub.add_parser("show", help="print the history table")
    s.add_argument("--model")
    s.set_defaults(func=show)

    args = ap.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
