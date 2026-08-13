"""A/B a loaded model on the ACTUAL dashboard tasks (runs against whatever model is
on llama-server :8080). Measures speed + quality for problem generation and grading.
Run once per model (swap the server's -m between runs)."""
from __future__ import annotations
import time, sys
import generate, study, tracks

label = sys.argv[1] if len(sys.argv) > 1 else "model"
cfg = tracks.load_track("math")
scoped = study.studied_pool(cfg)

# ── problem generation (5 problems w/ solutions, x3) ───────────────────────────
gen_times, n_probs, n_sol, samples = [], 0, 0, []
for i in range(3):
    t0 = time.time()
    try:
        probs = generate.generate(scoped, 5)
    except Exception:
        probs = []
    gen_times.append(time.time() - t0)
    n_probs += len(probs)
    n_sol += sum(1 for p in probs if (p.get("solution") or "").strip())
    if i == 0:
        samples = probs[:2]
avg_gen = sum(gen_times) / len(gen_times)

# ── grading accuracy + speed (known verdicts) ─────────────────────────────────
cases = [
    ("Solve 2x+3=7 for x", "x=2", "x=2", "correct"),
    ("Factor x^2-9", "(x-3)(x+3)", "(x+3)(x-3)", "correct"),
    ("Simplify (x^2-4)/(x-2)", "x+2", "x+2", "correct"),
    ("Solve 2x+3=7 for x", "x=2", "x=5", "incorrect"),
    ("Factor x^2-9", "(x-3)(x+3)", "(x-3)^2", "incorrect"),
    ("Compute 3/4 + 1/2", "5/4", "2/3", "incorrect"),
]
grade_times, right = [], 0
for prob, ref, ans, exp in cases:
    t0 = time.time()
    r = generate.grade_answer(prob, ref, ans)
    grade_times.append(time.time() - t0)
    v = r["verdict"]
    ok = (exp == "correct" and v == "correct") or (exp == "incorrect" and v in ("incorrect", "partial"))
    right += ok
avg_grade = sum(grade_times) / len(grade_times)

print(f"\n===== [{label}] =====")
print(f"GENERATION: {avg_gen:.1f}s/call avg · {n_probs} problems over 3 calls · "
      f"{n_sol}/{n_probs} have solutions")
print(f"GRADING:    {avg_grade:.1f}s/call avg · accuracy {right}/{len(cases)}")
print("--- sample generated problems ---")
for p in samples:
    print(f"  Q: {p.get('text','')[:75]}")
    print(f"    A: {(p.get('solution') or '')[:75]}")
