"""One-off: curate the Braver precalc pool for exam-day fitness.

For every exercise:
  1. SANITIZE the text — map Mathematical-Alphanumeric unicode (𝑏,𝑥,…) back to
     ASCII and strip stray LaTeX, so questions render instead of becoming gibberish.
     Original kept as `text_orig`.
  2. CLASSIFY with the local LLM (gpt-oss-20b) against a strict rubric → `exam_fit`
     (bool) + `exam_fit_reason`. Exam-fit = ONE clear gradeable final answer,
     self-contained (no figures/cross-refs), a compute/solve/simplify/factor task —
     NOT explain/discuss/prove/true-false/graph/make-an-example.

Idempotent & resumable: only classifies exercises without `exam_fit` yet.
Writes the pool in place and a report to data/pool-curation-report.json.
"""
from config import DASHBOARD_DATA
from __future__ import annotations
import json, re, unicodedata, time, threading
import concurrent.futures as cf
from pathlib import Path
from openai import OpenAI

VAULT = Path(DASHBOARD_DATA)
POOL = VAULT / "data/precalc-pool.json"
REPORT = VAULT / "data/pool-curation-report.json"
WORKERS = 4         # concurrent LLM requests (matches llama-server --parallel)
LLM = OpenAI(base_url="http://localhost:8080/v1", api_key="sk-none")
MODEL = "Qwen3.6-35B-A3B-UD-Q3_K_M.gguf"
BATCH = 8

def desans(s: str) -> str:
    return ''.join(unicodedata.normalize('NFKC', c) if 0x1D400 <= ord(c) <= 0x1D7FF else c
                   for c in (s or ""))

def plain_math(s: str) -> str:
    if not s: return s
    s = re.sub(r"\\frac\s*\{([^{}]*)\}\s*\{([^{}]*)\}", r"(\1)/(\2)", s)
    s = re.sub(r"\\sqrt\s*\{([^{}]*)\}", r"sqrt(\1)", s)
    s = s.replace("\\times","*").replace("\\cdot","·").replace("\\div","÷")
    s = s.replace("\\left","").replace("\\right","").replace("$","").replace("\\,"," ")
    s = re.sub(r"\\[()\[\]]","",s); s = re.sub(r"\\[a-zA-Z]+","",s)
    return re.sub(r"[ \t]+"," ",s).strip()

def clean(s: str) -> str:
    return plain_math(desans(s))

RUBRIC = (
 "You curate exercises from a precalculus textbook for use as AUTO-GRADED WRITTEN EXAM "
 "questions. For EACH exercise decide fit=true ONLY if ALL hold:\n"
 "  - it has ONE clear, specific final answer (a number or an algebraic expression) that "
 "can be checked for mathematical equivalence;\n"
 "  - it is FULLY self-contained: no reference to a figure/diagram/'figure at right', no "
 "reference to another exercise/example/'the box above'/'previous problem';\n"
 "  - the task is to COMPUTE/SOLVE/SIMPLIFY/FACTOR/EXPAND/EVALUATE/REWRITE something concrete.\n"
 "Set fit=false if it is: explain/discuss/prove/justify/'why', true-or-false, "
 "'make up'/'come up with an example', 'graph/sketch/plot', a story/lead-in with no concrete "
 "ask, open-ended, or depends on a figure or another exercise.\n"
 "Reply ONLY a JSON array, one object per exercise, SAME ORDER: "
 '[{"id":"...","fit":true|false,"reason":"<=6 words"}]'
)

# Deterministic disqualifiers the LLM tends to miss — override fit->unfit if matched.
HARD_UNFIT = re.compile(
    r"\b(exercise\s*\d|exercises\s*\d|the technique from|the box above|"
    r"(previous|preceding)\s+(problem|exercise|example)|example\s*\d|"
    r"figure|diagram|at right|shown (below|above|here)|pictured|"
    r"counterexample|make up|come up with|think of (some|a)|sketch the|graph the|plot the)\b",
    re.I)

def extract_arr(s: str):
    s = re.sub(r"^```(?:json)?","",s.strip()).rstrip("`").strip()
    i,j = s.find("["), s.rfind("]")
    return json.loads(s[i:j+1])

def classify(batch):
    body = "\n".join(f'{e["id"]}: {e["text"][:400]}' for e in batch)
    for attempt in range(3):
        try:
            r = LLM.chat.completions.create(model=MODEL,
                messages=[{"role":"user","content":RUBRIC+"\n\nEXERCISES:\n"+body}],
                temperature=0.0 if attempt else 0.1, max_tokens=2500)
            m = r.choices[0].message
            raw = (m.content or "").strip() or getattr(m,"reasoning_content","") or ""
            arr = extract_arr(raw)
            by = {str(o.get("id")): o for o in arr}
            if all(e["id"] in by for e in batch):
                return by
        except Exception:
            continue
    return None

def main():
    pool = json.loads(POOL.read_text())
    ex = pool["exercises"]
    # sanitize all (idempotent: keep original once)
    for e in ex:
        if "text_orig" not in e:
            e["text_orig"] = e["text"]
        e["text"] = clean(e["text_orig"])
    todo = [e for e in ex if "exam_fit" not in e]
    batches = [todo[i:i+BATCH] for i in range(0, len(todo), BATCH)]
    print(f"{len(ex)} exercises · {len(todo)} to classify · {len(batches)} batches · {WORKERS} concurrent", flush=True)
    lock = threading.Lock()
    done = 0
    # classify batches concurrently (server has --parallel slots); pool mutation +
    # checkpoint write serialized under a lock.
    with cf.ThreadPoolExecutor(max_workers=WORKERS) as exr:
        for batch, by in ((b, r) for b, r in
                          zip(batches, exr.map(classify, batches))):
            with lock:
                for e in batch:
                    o = (by or {}).get(e["id"]) if by else None
                    if o is None:
                        e["exam_fit"] = False; e["exam_fit_reason"] = "unclassified (llm fail)"
                    else:
                        fit = bool(o.get("fit"))
                        reason = str(o.get("reason", ""))[:60]
                        if fit and HARD_UNFIT.search(e["text"]):
                            fit, reason = False, "override: figure/ref/open-ended"
                        e["exam_fit"] = fit
                        e["exam_fit_reason"] = reason
                done += len(batch)
                POOL.write_text(json.dumps(pool, ensure_ascii=False, indent=2))  # checkpoint
            print(f"  {done}/{len(todo)} classified", flush=True)
    fit = [e for e in ex if e.get("exam_fit")]
    from collections import Counter
    report = {
        "total": len(ex), "fit": len(fit), "unfit": len(ex)-len(fit),
        "fit_by_chapter": dict(sorted(Counter(e["chapter"] for e in fit).items())),
        "unfit_reasons_sample": [ {"id":e["id"],"reason":e["exam_fit_reason"],"text":e["text"][:90]}
                                  for e in ex if not e.get("exam_fit") ][:40],
    }
    REPORT.write_text(json.dumps(report, ensure_ascii=False, indent=2))
    print("DONE", report["fit"], "fit /", report["unfit"], "unfit", flush=True)

if __name__ == "__main__":
    main()
