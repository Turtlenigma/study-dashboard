"""Quality-first A/B: runs the loaded model on (1) a tricky grading set with known
verdicts — equivalence subtleties are where weak models fail — and (2) problem
generation, dumping full problem+solution text so correctness can be reviewed.
Run once per model (swap server -m between runs)."""
from __future__ import annotations
import time, sys
import generate, study, tracks

label = sys.argv[1] if len(sys.argv) > 1 else "model"

# ── grading quality: equivalence + wrongness, known verdicts ──────────────────
# (problem, reference, student, expected)  expected: 'correct' or 'wrong'
CASES = [
    ("Expand 2(x-3)", "2x-6", "2x-6", "correct"),
    ("Expand 2(x-3)", "2x-6", "2(x-3)", "correct"),          # unexpanded but equal
    ("Factor x^2-1", "(x-1)(x+1)", "(x+1)(x-1)", "correct"), # order
    ("Simplify (2x-6)/2", "x-3", "x-3", "correct"),
    ("Simplify sqrt(8)", "2*sqrt(2)", "2sqrt(2)", "correct"),
    ("Compute 3/4 + 1/2", "5/4", "1.25", "correct"),          # decimal form
    ("Factor x^2+2x+1", "(x+1)^2", "(x+1)(x+1)", "correct"),
    ("Solve x^2=9", "x=3 or x=-3", "x=±3", "correct"),
    # wrong ones
    ("Expand 2(x-3)", "2x-6", "2x-3", "wrong"),               # dropped distribute
    ("Factor x^2-9", "(x-3)(x+3)", "(x-3)^2", "wrong"),
    ("Compute 3/4 + 1/2", "5/4", "2/3", "wrong"),
    ("Simplify sqrt(8)", "2*sqrt(2)", "4*sqrt(2)", "wrong"),
    ("Solve x+5=12", "x=7", "x=8", "wrong"),
    ("Solve x^2=9", "x=3 or x=-3", "x=3", "wrong"),           # missed -3
    # harder discriminators
    ("Simplify (x^3-8)/(x-2)", "x^2+2x+4", "x^2+2x+4", "correct"),   # diff of cubes
    ("Rationalize 1/(sqrt(3)-1)", "(sqrt(3)+1)/2", "(1+sqrt(3))/2", "correct"),
    ("Simplify (x^2-5x+6)/(x^2-9)", "(x-2)/(x+3)", "(x-2)/(x+3)", "correct"),
    ("Simplify (x^3-8)/(x-2)", "x^2+2x+4", "x^2-2x+4", "wrong"),     # sign error
    ("Solve |x-2|=5", "x=7 or x=-3", "x=7", "wrong"),               # missed -3
]
gt, right, miss = [], 0, []
for prob, ref, ans, exp in CASES:
    t0 = time.time()
    r = generate.grade_answer(prob, ref, ans)
    gt.append(time.time() - t0)
    v = r["verdict"]
    ok = (exp == "correct" and v == "correct") or (exp == "wrong" and v in ("incorrect", "partial"))
    right += ok
    if not ok:
        miss.append(f"   MISS [{prob} | got {v}, expected {exp}] ans={ans}")
print(f"\n===== [{label}] =====")
print(f"GRADING QUALITY: {right}/{len(CASES)} correct verdicts · {sum(gt)/len(gt):.1f}s/call")
for m in miss:
    print(m)

# ── generation: dump full problem + solution for correctness review ───────────
cfg = tracks.load_track("math")
scoped = study.studied_pool(cfg)
t0 = time.time()
try:
    probs = generate.generate(scoped, 6)
except Exception as e:
    probs = []
print(f"GENERATION: {len(probs)} problems in {time.time()-t0:.1f}s — review for correctness:")
for i, p in enumerate(probs, 1):
    print(f"  [{i}] {p.get('text','')}")
    print(f"      SOL: {p.get('solution','')}")
