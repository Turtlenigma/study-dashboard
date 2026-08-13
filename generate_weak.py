"""Bake concept-based problems for topics whose textbook exercises are all
proofs/explanations (no exam-fit pool material) — so weak-topic emphasis has
something to draw from. Tagged to the right pool (chapter, section-slug) so the
frontier scope + weak-emphasis match, with the topic's own label for the flag.

Strict ASCII math + render-clean (see generate.generate_from_concept) so questions
display nicely. Resumable: skips specs already present in the store. Run again with
new specs as new weak topics appear.

    python3 generate_weak.py
"""
from __future__ import annotations
import json
from pathlib import Path
import generate

STORE = Path("~/dashboard-data/data/precalc-generated.json")
TARGET = 8

# (label shown + flag key, pool section-slug for scoping, chapter, concept to test)
WEAK_SPECS = [
    ("Arithmetic of Negative Numbers", "negative-numbers", 1,
     "Sign rules for signed arithmetic: negative*negative=positive, negative*positive=negative, "
     "a-(-b)=a+b, and dividing signs follow the same rule. Evaluate signed numeric expressions "
     "with several operations and parentheses."),
    ("Multiplying and Reducing Fractions", "fraction-multiplication", 1,
     "Multiply fractions (a/b)*(c/d)=(ac)/(bd) and reduce to lowest terms by cancelling common "
     "factors; reduce a single fraction to lowest terms. Use small whole numbers and variables."),
    ("Factoring Polynomials", "factoring", 1,
     "Factor polynomials: pull out the greatest common factor, factor quadratics x^2+bx+c and "
     "ax^2+bx+c into binomials, and use difference of squares a^2-b^2=(a-b)(a+b). Give the fully "
     "factored form."),
    ("Difference of Cubes", "factoring", 1,
     "Sum and difference of cubes: a^3-b^3=(a-b)(a^2+ab+b^2) and a^3+b^3=(a+b)(a^2-ab+b^2). "
     "Factor expressions of this form completely; use small bases like 8=2^3, 27=3^3, 64=4^3."),
]


def main():
    store = json.loads(STORE.read_text()) if STORE.exists() else \
        {"generated": "", "track": "math", "sections_done": [], "problems": []}
    have = {p.get("section_label") for p in store["problems"]}
    seen = {generate._norm(p["text"]) for p in store["problems"]}
    print(f"store has {len(store['problems'])} problems; generating weak specs", flush=True)
    for label, slug, ch, concept in WEAK_SPECS:
        if label in have:
            print(f"  {label}: already present — skip", flush=True)
            continue
        probs = generate.generate_from_concept(concept, label, TARGET, ch)
        added = 0
        for p in probs:
            nt = generate._norm(p["text"])
            if not nt or nt in seen:
                continue
            seen.add(nt)
            store["problems"].append({
                "id": f"gw_{ch}_{slug[:10]}_{len(store['problems'])+1}",
                "chapter": ch, "section": label, "section_slug": slug,
                "section_label": label, "difficulty": p.get("difficulty", "medium"),
                "text": p["text"], "solution": p["solution"], "generated": True,
            })
            added += 1
        STORE.write_text(json.dumps(store, ensure_ascii=False, indent=2))  # checkpoint
        print(f"  {label} (->ch{ch}/{slug}): +{added}  (store now {len(store['problems'])})", flush=True)
    print("DONE", flush=True)


if __name__ == "__main__":
    main()
