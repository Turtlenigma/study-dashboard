import json
from datetime import date, timedelta
from pathlib import Path

_JSON = Path(__file__).parent / "data" / "finance.json"


def load() -> dict:
    return json.loads(_JSON.read_text(encoding="utf-8"))


def _snapshot(data: dict) -> None:
    today = date.today().isoformat()
    debt = round(sum(x["amount"] for x in data["debts"] if not x["paid"]), 2)
    balance = round(data["savings"]["balance"], 2)
    history = data.setdefault("history", [])
    if history and history[-1]["date"] == today:
        history[-1]["debt"] = debt
        history[-1]["savings"] = balance
    else:
        history.append({"date": today, "debt": debt, "savings": balance})


def _save(data: dict, snapshot: bool = False) -> None:
    # only debt/savings changes are chart-relevant; bill ticks and todos must not
    # add history points
    if snapshot:
        _snapshot(data)
    data["updated"] = date.today().isoformat()
    _JSON.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


def roll_date(year: int, month: int) -> date:
    """Payday: the 25th, or the preceding Friday when the 25th falls on a weekend.
    Precomputed roll dates 2026-07 → 2027-12 (weekend-shifted ones marked):
    2026: 24 Jul*, 25 Aug, 25 Sep, 23 Oct*, 25 Nov, 25 Dec
    2027: 25 Jan, 25 Feb, 25 Mar, 23 Apr*, 25 May, 25 Jun,
          23 Jul*, 25 Aug, 24 Sep*, 25 Oct, 25 Nov, 24 Dec*"""
    d = date(year, month, 25)
    if d.weekday() == 5:  # Saturday
        d -= timedelta(days=1)
    elif d.weekday() == 6:  # Sunday
        d -= timedelta(days=2)
    return d


def cycle_start(today: date | None = None) -> str:
    """Cycles run payday to payday (see roll_date). Returns the current cycle's start."""
    t = today or date.today()
    r = roll_date(t.year, t.month)
    if t < r:
        prev = t.replace(day=1) - timedelta(days=1)
        r = roll_date(prev.year, prev.month)
    return r.isoformat()


def toggle_bill(bill_id: str) -> None:
    d = load()
    key = cycle_start()
    ticks = d.setdefault("bill_ticks", {}).setdefault(key, [])
    if bill_id in ticks:
        ticks.remove(bill_id)
    else:
        ticks.append(bill_id)
    _save(d)


def toggle_debt(debt_id: str) -> None:
    d = load()
    for item in d["debts"]:
        if item["id"] == debt_id:
            item["paid"] = not item["paid"]
            break
    _save(d, snapshot=True)


def toggle_todo(todo_id: str) -> None:
    d = load()
    for item in d["todos"]:
        if item["id"] == todo_id:
            item["done"] = not item["done"]
            # The view rule (owner): a done line stays visible for its day and
            # leaves the next — so completion is dated. Reopening clears it.
            if item["done"]:
                item["done_at"] = date.today().isoformat()
            else:
                item.pop("done_at", None)
            break
    _save(d)


def set_savings(balance: float) -> None:
    d = load()
    d["savings"]["balance"] = round(balance, 2)
    _save(d, snapshot=True)


def _fun(d: dict) -> dict:
    return d.setdefault("fun", {"monthly": 500, "start": "2026-07-24", "entries": []})


def _paydays_between(start: date, end: date) -> int:
    """Number of paydays (roll dates) in [start, end] inclusive."""
    n = 0
    y, m = start.year, start.month
    while (y, m) <= (end.year, end.month):
        r = roll_date(y, m)
        if start <= r <= end:
            n += 1
        m += 1
        if m > 12:
            y, m = y + 1, 1
    return n


def add_fun_entry(text: str, amount: float) -> None:
    d = load()
    _fun(d)["entries"].append({
        "date": date.today().isoformat(),
        "text": text.strip(),
        "amount": round(float(amount), 2),
    })
    _save(d)


def delete_fun_entry(idx: int) -> None:
    d = load()
    entries = _fun(d)["entries"]
    if 0 <= idx < len(entries):
        entries.pop(idx)
        _save(d)


def nearest_deadline(todos: list, today: date | None = None) -> dict | None:
    """The one deadline the To do head may carry: nearest open dated item.

    Mortality is structural — a done or past-due item simply stops matching, so
    the number vanishes the way tasks vanish. Max-one is structural too: this
    returns a single dict, never a list. The label is the todo text's first
    word, per the brief (D5): one JSON field, no second naming scheme.
    """
    t0 = today or date.today()
    live = [t for t in todos
            if t.get("due") and not t["done"] and date.fromisoformat(t["due"]) >= t0]
    if not live:
        return None
    item = min(live, key=lambda t: t["due"])
    return {"label": item["text"].split()[0].rstrip(":,·—"),
            "days": (date.fromisoformat(item["due"]) - t0).days}


def summary() -> dict:
    d = load()
    unpaid = [x for x in d["debts"] if not x["paid"]]
    total_owed = sum(x["amount"] for x in unpaid)
    open_todos = sum(1 for t in d["todos"] if not t["done"])
    sv = d["savings"]
    balance = sv["balance"]
    floor_goal = sv["floor_goal"]
    savings_pct = min(round(balance / floor_goal * 100, 1), 100) if floor_goal else 0
    key = cycle_start()
    ticks = d.get("bill_ticks", {}).get(key, [])
    bills = []
    for b in d.get("bills", []):
        state = ("auto" if b["auto"] else
                 "disabled" if b["disabled"] else
                 "paid" if b["id"] in ticks else "open")
        bills.append({**b, "state": state})
    cs = date.fromisoformat(key)
    nm = (cs.replace(day=1) + timedelta(days=32)).replace(day=1)
    ce = roll_date(nm.year, nm.month) - timedelta(days=1)
    bills_open = sum(1 for b in bills if b["state"] == "open")
    fun = _fun(d)
    topped_up = _paydays_between(date.fromisoformat(fun["start"]), date.today()) * fun["monthly"]
    fun_view = {
        "monthly": fun["monthly"],
        "balance": round(topped_up - sum(e["amount"] for e in fun["entries"]), 2),
        "spent_cycle": round(sum(e["amount"] for e in fun["entries"] if e["date"] >= key), 2),
        "entries": [{**e, "idx": i} for i, e in enumerate(fun["entries"])][::-1][:10],
    }
    return {
        "deadline": nearest_deadline(d["todos"]),
        "epoch": d.get("epoch"),
        "fun": fun_view,
        "bills": bills,
        "bills_open": bills_open,
        "cycle_label": f"{cs.strftime('%d %b')} → {ce.strftime('%d %b')}",
        "debts": d["debts"],
        "total_owed": round(total_owed, 2),
        "unpaid_count": len(unpaid),
        "todos": d["todos"],
        "open_todos": open_todos,
        "savings": sv,
        "savings_pct": savings_pct,
        "history": d.get("history", []),
        "updated": d["updated"],
    }
