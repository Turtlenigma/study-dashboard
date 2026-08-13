#!/usr/bin/env python3
"""Stress-test the drill/exam problem generator across 100 randomized book scopes."""
import sys, json, random, time, re
sys.path.insert(0, ".")
import generate

POOL = json.load(open("~/dashboard-data/data/precalc-pool.json"))["exercises"]
BY_CH = {}
for e in POOL:
    BY_CH.setdefault(e["chapter"], []).append(e)
CHS = sorted(BY_CH)
LATEX = re.compile(r"\\frac|\\sqrt|\\[a-zA-Z]+|\$|\\\(|\\\)")
N = 100


def random_scope():
    mode = random.choice(["cumulative", "window", "single", "tail", "frontier", "frontier"])
    if mode == "cumulative":
        sel = CHS[: random.randint(1, len(CHS))]; desc = f"ch1..{sel[-1]}"
    elif mode == "window":
        i = random.randint(0, len(CHS) - 1); j = random.randint(i, len(CHS) - 1)
        sel = CHS[i:j + 1]; desc = f"ch{sel[0]}..{sel[-1]} window"
    elif mode == "single":
        c = random.choice(CHS); sel = [c]; desc = f"ch{c} only"
    elif mode == "tail":
        i = random.randint(0, len(CHS) - 1); sel = CHS[i:]; desc = f"ch{sel[0]}..{sel[-1]} tail"
    else:  # frontier: full chapters before + partial last chapter (sections prefix)
        sel = CHS[: random.randint(1, len(CHS))]; desc = f"ch1..{sel[-1]} +frontier"
    scoped = []
    for c in sel:
        scoped += BY_CH[c]
    if mode == "frontier" and sel:
        last = sel[-1]
        secs = []
        for e in sorted(BY_CH[last], key=lambda x: x.get("exercise", 0)):
            if e["section"] not in secs:
                secs.append(e["section"])
        keep = set(secs[: random.randint(1, len(secs))])
        scoped = [e for e in scoped if e["chapter"] != last] + [e for e in BY_CH[last] if e["section"] in keep]
    prioritize = set()
    if random.random() < 0.35 and scoped:
        w = random.choice(scoped); prioritize = {f"{w['chapter']}:{w['section']}"}
    return desc, scoped, prioritize


results = []
for i in range(N):
    desc, scoped, prioritize = random_scope()
    scoped_chs = sorted({e["chapter"] for e in scoped})
    t0 = time.time()
    try:
        probs = generate.generate_or_fallback(scoped, 5, prioritize)
        err = None
    except Exception as e:
        probs = []; err = str(e)[:140]
    dt = time.time() - t0
    checks = []
    for p in probs:
        txt = p.get("text", ""); sol = p.get("solution", "")
        checks.append({
            "generated": bool(p.get("generated")),
            "self_contained": generate._is_self_contained(txt),
            "complete": generate._looks_complete(txt),
            "has_solution": bool(sol.strip()),
            "no_latex": not bool(LATEX.search(txt + sol)),
            "in_scope": p.get("chapter") in scoped_chs,
        })
    norm = [generate._norm(p["text"]) for p in probs]
    results.append({
        "i": i, "desc": desc, "scoped_chs": scoped_chs, "n_scoped": len(scoped),
        "prioritize": list(prioritize), "returned": len(probs), "err": err,
        "dt": round(dt, 1), "dupes": len(norm) - len(set(norm)), "checks": checks,
        "sample": probs[0]["text"][:90] if probs else None,
    })
    print(f"{i+1:3}/{N}  {desc:24} chs{scoped_chs}  → {len(probs)} in {dt:4.1f}s"
          + (f"  ERR {err}" if err else ""), flush=True)

json.dump(results, open("/tmp/genstress.json", "w"))
print("DONE → /tmp/genstress.json")
