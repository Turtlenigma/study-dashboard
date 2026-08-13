"""Pre-bake a large store of synthetic exam problems (WITH solutions) so the weekly
exam can be assembled INSTANTLY from vetted problems — the unreliable local LLM is
left mostly to grading, not live generation.

For each exam-fit section we LLM-generate TARGET fresh, self-contained problems in
the spirit of that section's real Braver exercises (reusing generate.generate, which
already enforces: self-contained, complete, plain-text math, no complex numbers, a
worked solution, deduped). Each problem is tagged with its source chapter + section
SLUG so it only surfaces once that area is actually studied (frontier-respected via
the same (chapter, slug) match the book pool uses).

Studied sections are generated FIRST so an exam can be built/audited before the whole
run finishes. Resumable & idempotent: skips sections already in the store.

    python3 generate_pool.py            # all sections, studied-first
Outputs data/precalc-generated.json.
"""
from config import DASHBOARD_DATA
from __future__ import annotations
import json, time, threading
import concurrent.futures as cf
from pathlib import Path

import generate, study, tracks

VAULT = Path(DASHBOARD_DATA)
POOL = VAULT / "data/precalc-pool.json"
STORE = VAULT / "data/precalc-generated.json"
TARGET = 8          # synthetic problems to bank per section
TRACK = "math"
WORKERS = 4         # concurrent LLM requests (matches llama-server --parallel)


def _load_store() -> dict:
    if STORE.exists():
        return json.loads(STORE.read_text())
    return {"generated": "", "source": "LLM variants of exam-fit Braver pool exercises",
            "track": TRACK, "sections_done": [], "problems": []}


def main():
    cfg = tracks.load_track(TRACK)
    pool = json.loads(POOL.read_text())["exercises"]
    fit = [e for e in pool if e.get("exam_fit")]
    # group exam-fit exemplars by (chapter, section-slug)
    sections: dict[tuple, dict] = {}
    for e in fit:
        k = (e["chapter"], e["section"])
        sections.setdefault(k, {"chapter": e["chapter"], "slug": e["section"],
                                "label": e.get("section_label", e["section"]),
                                "exemplars": []})["exemplars"].append(e)
    # studied sections first
    studied = {(e["chapter"], e["section"]) for e in study.studied_pool(cfg)}
    order = sorted(sections.keys(), key=lambda k: (k not in studied, k[0], k[1]))

    store = _load_store()
    done = set(tuple(x) for x in store["sections_done"])
    seen_text = {generate._norm(p["text"]) for p in store["problems"]}
    todo = [k for k in order if k not in done]
    print(f"{len(order)} sections | {len(done)} done | {len(todo)} to do | "
          f"target {TARGET}/section | {WORKERS} concurrent", flush=True)

    lock = threading.Lock()

    def _gen(k):
        sec = sections[k]
        try:
            return k, generate.generate(sec["exemplars"], TARGET), None
        except Exception as e:
            return k, None, e

    # LLM calls run concurrently (server has --parallel slots); the store mutation +
    # checkpoint write is serialized under a lock so the JSON never races.
    with cf.ThreadPoolExecutor(max_workers=WORKERS) as ex:
        for k, probs, err in (f.result() for f in cf.as_completed(
                [ex.submit(_gen, k) for k in todo])):
            sec = sections[k]
            ch, slug, label = sec["chapter"], sec["slug"], sec["label"]
            tag = "studied" if k in studied else "future"
            if probs is None:
                print(f"  ch{ch}/{slug} [{tag}] FAILED ({type(err).__name__}) — retry next run", flush=True)
                continue
            with lock:
                added = 0
                for p in probs:
                    nt = generate._norm(p["text"])
                    sol = (p.get("solution") or "").strip()
                    if not nt or nt in seen_text or len(sol) < 4:
                        continue
                    seen_text.add(nt)
                    store["problems"].append({
                        "id": f"gx_{ch}_{slug[:10]}_{len(store['problems'])+1}",
                        "chapter": ch, "section": label, "section_slug": slug,
                        "section_label": label, "difficulty": p.get("difficulty", "medium"),
                        "text": p["text"], "solution": sol, "generated": True,
                    })
                    added += 1
                store["sections_done"].append(list(k))
                store["generated"] = time.strftime("%Y-%m-%d")
                STORE.write_text(json.dumps(store, ensure_ascii=False, indent=2))  # checkpoint
            print(f"  ch{ch}/{slug} [{tag}] +{added}  (store now {len(store['problems'])})", flush=True)

    from collections import Counter
    by_ch = Counter(p["chapter"] for p in store["problems"])
    print(f"DONE — {len(store['problems'])} problems across {len(store['sections_done'])} sections", flush=True)
    print("by chapter:", dict(sorted(by_ch.items())), flush=True)


if __name__ == "__main__":
    main()
