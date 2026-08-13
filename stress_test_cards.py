#!/usr/bin/env python3
"""Stress-test SRS card quality: generate N cards across the deck and LLM-judge each
for answer-leakage and well-formedness."""
import sys, json, random, time
sys.path.insert(0, ".")
import db, generate, review

CONCEPTS = db.all_concepts("math")
ANGLES = [a for tier in review.ANGLE_TIERS for a in tier]
N = 50


def judge(statement, q, a):
    prompt = (
        "Review this flashcard for quality.\n"
        f"CONCEPT it should test: {statement}\n"
        f"QUESTION shown to student: {q}\n"
        f"CORRECT ANSWER: {a}\n\n"
        "1) LEAK — does the QUESTION give away or strongly imply the answer, so the "
        "student barely has to recall anything? yes/no\n"
        "2) QUALITY — is it a clear, well-formed, non-redundant question that genuinely "
        "tests the concept? good/weak/bad\n"
        'Reply ONLY JSON: {"leak":"yes|no","quality":"good|weak|bad","reason":"short"}'
    )
    try:
        resp = generate.LLM.chat.completions.create(
            model=generate.MODEL, messages=[{"role": "user", "content": prompt}],
            temperature=0.1, max_tokens=900)
        m = resp.choices[0].message
        raw = (m.content or "").strip() or getattr(m, "reasoning_content", "") or ""
        o = generate._extract_obj(raw)
        return {"leak": str(o.get("leak", "?")).lower(), "quality": str(o.get("quality", "?")).lower(),
                "reason": (o.get("reason") or "")[:80]}
    except Exception as e:
        return {"leak": "?", "quality": "?", "reason": f"judge-err {e}"[:60]}


results = []
for i in range(N):
    c = random.choice(CONCEPTS); angle = random.choice(ANGLES)
    card = generate.generate_card(c["statement"], c.get("topic") or "", angle)
    j = judge(c["statement"], card["question"], card["answer"])
    good = j["leak"] == "no" and j["quality"] == "good"
    results.append({"i": i, "angle": angle, "statement": c["statement"][:40],
                    "q": card["question"], "a": card["answer"], **j, "good": good})
    print(f"{i+1:2}/{N} [{'GOOD' if good else 'weak' if j['quality']!='bad' and j['leak']!='yes' else 'BAD '}] "
          f"leak={j['leak']:3} q={j['quality']:4} | {card['question'][:50]}", flush=True)

json.dump(results, open("/tmp/cardstress.json", "w"))
g = sum(1 for r in results if r["good"]); leak = sum(1 for r in results if r["leak"] == "yes")
print(f"\nGOOD (no-leak + good): {g}/{N} ({100*g//N}%) · leaked: {leak}/{N} ({100*leak//N}%)")
print("DONE → /tmp/cardstress.json")
