"""Spaced-repetition that never repeats itself.

The scheduled unit is the CONCEPT (SM-2 state lives on it). The card is generated
fresh every review with new wording + a rotating cognitive angle that escalates as
the concept matures — so you recall the concept, never a memorised sentence.

concept (persistent, SM-2)  →  generate fresh card  →  type answer  →  LLM grades
   ↑─────────────────── SM-2 reschedules the concept ───────────────────┘
"""
from __future__ import annotations

import random
import threading
from datetime import date, timedelta

import db
import generate
import study

# Cards served per day. The deck holds up to DECK_CAP concepts (db.py) but seeds
# them all due-today, so without this the tile shows the whole deck as one pile.
# 7/day suits the ~3×/week cadence he set: a session is a few minutes, and finishing
# it is possible — which is the difference between a habit and a standing debt.
SESSION_CAP = 7

# angle escalates with maturity (reps). Mix of concrete (compute an instance) and
# verbal (describe the method) — the verbal ones train linguistic reasoning; the prompt
# keeps them to one concise clause and the filter rejects any that leak the answer.
ANGLE_TIERS = [
    ["give a simple concrete instance to work out",
     "ask concisely for the method or rule (one clear question, no hints)"],       # reps 0–1
    ["ask the student to describe the method in their own words",
     "ask the student to produce their own example of it"],                        # reps 2–3
    ["apply it to a fresh, less obvious case",
     "ask the student to explain WHY it holds, in words",
     "compare it to a related rule"],                                              # reps 4+
]


def _angle(reps: int) -> str:
    tier = ANGLE_TIERS[min(reps // 2, len(ANGLE_TIERS) - 1)]
    return random.choice(tier)


def _sm2(c: dict, quality: int) -> dict:
    """Standard SM-2. quality: 4 correct · 3 partial · 1 incorrect."""
    ease, interval, reps, lapses = c["ease"] or 2.5, c["interval"] or 0, c["reps"] or 0, c["lapses"] or 0
    if quality < 3:
        reps, interval, lapses = 0, 1, lapses + 1
        ease = max(1.3, ease - 0.2)
    else:
        interval = 1 if reps == 0 else (6 if reps == 1 else round(interval * ease))
        reps += 1
        ease = max(1.3, ease + (0.1 - (5 - quality) * (0.08 + (5 - quality) * 0.02)))
    due = (date.today() + timedelta(days=interval)).isoformat()
    return {"ease": round(ease, 3), "interval": interval, "reps": reps, "lapses": lapses, "due": due}


def sync_concepts(track_cfg: dict) -> int:
    """Auto-seed SRS concepts for any in-scope section that hasn't been seeded yet —
    the frontier→cards loop. When you complete a section, the LLM reads its pool
    exercises and adds its key concepts to the deck (due today). Idempotent."""
    track = track_cfg["id"]
    secs: dict = {}
    for e in study.studied_pool(track_cfg):           # in-scope exercises (reading frontier)
        key = (e["chapter"], e["section"])
        secs.setdefault(key, [e.get("section_label", e["section"]), []])[1].append(e)
    seeded = study.seeded_sections(track_cfg)
    added = 0
    for (ch, slug), (label, exs) in secs.items():
        sid = f"{ch}:{slug}"
        if sid in seeded:
            continue
        for stmt in generate.extract_concepts(label, exs):
            if db.add_concept(track, label, stmt, date.today().isoformat()):
                added += 1
        study.mark_section_seeded(track_cfg, sid)
    rebalance_deck(track_cfg)          # hold the deck at cap, ~half weak / half broad
    return added


def sync_concepts_async(track_cfg: dict) -> None:
    """Run the seed in the background (LLM calls) so a section tap stays instant."""
    threading.Thread(target=sync_concepts, args=(track_cfg,), daemon=True).start()


def _weak_phrases(track_cfg: dict) -> list[str]:
    """Content phrases that mark a concept 'weak': the flagged weak exam topics + the
    labels of flagged weak sections (the same signal the exams emphasise)."""
    import json
    phrases = {t.lower() for t in study.weak_topics(track_cfg)}
    try:
        pool = json.load(open(study.VAULT / track_cfg["pool"]))["exercises"]
        slug2label = {f"{e['chapter']}:{e.get('section')}": (e.get("section_label") or "")
                      for e in pool}
        for slug in study.weak_sections(track_cfg):
            if slug2label.get(slug):
                phrases.add(slug2label[slug].lower())
    except Exception:
        pass
    return [p for p in phrases if len(p) >= 4]


def _is_weak(c: dict, phrases: list[str]) -> bool:
    """Weak = you've lapsed on it, OR its content sits in a flagged-weak section/topic."""
    if (c.get("lapses") or 0) > 0:
        return True
    hay = ((c.get("topic") or "") + " " + (c.get("statement") or "")).lower()
    return any(p in hay for p in phrases)


def rebalance_deck(track_cfg: dict) -> dict:
    """Hold the SRS deck at DECK_CAP, composed ~half weak / half broad. Within each side
    keep the most-urgent (lowest interval, soonest due) and retire the most-mastered;
    if one side is short, its spare slots go to the other. Idempotent — run after seeding."""
    track = track_cfg["id"]
    cap = db.DECK_CAP.get(track)
    cs = db.all_concepts(track)
    if not cap or not cs:
        return {"total": len(cs), "weak": 0, "broad": 0}
    phrases = _weak_phrases(track_cfg)
    urg = lambda c: (c.get("interval") or 0, c.get("due") or "", c["id"])
    weak = sorted((c for c in cs if _is_weak(c, phrases)), key=urg)
    broad = sorted((c for c in cs if not _is_weak(c, phrases)), key=urg)
    wq, bq = cap // 2, cap - cap // 2
    if len(weak) < wq:                       # not enough weak → broad takes the slack
        wq, bq = len(weak), min(len(broad), cap - len(weak))
    elif len(broad) < bq:                    # not enough broad → weak takes the slack
        bq, wq = len(broad), min(len(weak), cap - len(broad))
    keep = {c["id"] for c in weak[:wq]} | {c["id"] for c in broad[:bq]}
    drop = [c["id"] for c in cs if c["id"] not in keep]
    if drop:
        cc = db._conn()
        q = ",".join("?" * len(drop))
        cc.execute(f"DELETE FROM active_cards WHERE track=? AND concept_id IN ({q})", [track] + drop)
        cc.execute(f"DELETE FROM concepts WHERE id IN ({q})", drop)
        cc.commit()
    return {"total": wq + bq, "weak": wq, "broad": bq}


def counts(track: str) -> dict:
    return db.concept_counts(track, date.today().isoformat())


def session_left(track: str) -> int:
    """How many cards today's session still owes. The deck seeds every new concept
    due-today, so the raw backlog can be the whole deck at once — an unfinishable
    pile reads as a debt notice and never becomes a habit. Serve at most SESSION_CAP
    per day so a session is short and completable; the rest simply waits."""
    c = counts(track)
    return max(0, min(c["pending"], SESSION_CAP - c["done_today"]))


def daily_status(track_cfg: dict) -> dict:
    """The home TODAY tile — daily card practice (this replaces the retired drill)."""
    track = track_cfg["id"]
    c = counts(track)
    total, backlog, done_today = c["total"], c["pending"], c["done_today"]
    left = session_left(track)
    if not total:
        done, sub = False, "no deck yet"
    elif left == 0 and done_today:
        extra = f" · {backlog} still queued" if backlog else ""
        done, sub = True, f"session done — {done_today} reviewed{extra}"
    elif left == 0:
        done, sub = True, "caught up · practice freely"
    else:
        sub = f"{left} card{'s' if left != 1 else ''}"
        if backlog > left:
            sub += f" · {backlog - left} queued behind"
        done = False
    return {"kind": "daily", "label": "Daily cards", "done": done, "sub": sub,
            "graded": done_today, "left": left,
            "total": min(SESSION_CAP, done_today + left) or total,
            "link": f"/track/{track}/review"}


def _make_and_stash(track: str, c: dict) -> dict:
    """Generate a fresh card for a concept and stash it (idempotent — skips if one
    is already stashed, e.g. from a prefetch)."""
    existing = db.get_active_card(track, c["id"])
    if existing:
        return existing
    angle = _angle(c["reps"] or 0)
    card = generate.generate_card(c["statement"], c.get("topic") or "", angle)
    db.set_active_card(track, c["id"], card["question"], card["answer"], angle)
    return {"question": card["question"], "expected": card["answer"]}


def _best_card(c: dict, k: int = 3) -> tuple[dict, str]:
    """Over-generate-and-filter: make up to k candidate cards, LLM-judge each for
    leakage + quality, keep the best. Stops early on a clean+good one."""
    statement, topic = c["statement"], c.get("topic") or ""
    best, best_angle, best_score = None, "", -1
    for _ in range(k):
        angle = _angle(c["reps"] or 0)
        card = generate.generate_card(statement, topic, angle)
        if card["question"].startswith("Recall and state this concept fully"):
            continue                  # generation failed → not a usable candidate
        if not generate.mental_friendly(card["answer"], card["question"]):
            continue                  # calculator-territory → disqualified
        j = generate.judge_card(statement, card["question"], card["answer"])
        score = (2 if j["leak"] == "no" else 0) + \
                {"good": 2, "weak": 1, "bad": 0}.get(j["quality"], 1)
        if score > best_score:
            best, best_angle, best_score = card, angle, score
        if best_score >= 4:           # no-leak + good → can't do better
            break
    if best is None:                  # nothing clean → a guaranteed-mental "state the rule"
        return {"question": f"Recall and state this concept fully: {statement}",
                "answer": statement}, "state"
    return best, best_angle


def build_deck(track_cfg: dict) -> int:
    """Pre-render the best card for every concept (over-generate-and-filter). Run once
    on creation, nightly at ~03:30 after the vault jobs, and on the manual button — so
    review serves instantly with zero live strain, and only high-quality cards land."""
    track = track_cfg["id"]
    n = 0
    for c in db.all_concepts(track):
        card, angle = _best_card(c)
        if not card:                  # every candidate failed → keep the existing card
            continue
        db.set_active_card(track, c["id"], card["question"], card["answer"], angle)
        n += 1
    return n


def rebuild_async(track_cfg: dict) -> None:
    """Kick off a deck rebuild in the background (for the manual button)."""
    threading.Thread(target=build_deck, args=(track_cfg,), daemon=True).start()


def next_card(track_cfg: dict, practice: bool = False) -> dict | None:
    """Serve a PRE-RENDERED card (instant, no live LLM).
    - scheduled (default): the next DUE concept (SM-2 drives long-term retention).
    - practice: any concept at random, endlessly — free drilling that does NOT touch
      the schedule, so you can redo the deck as much as you want."""
    track = track_cfg["id"]
    if practice:
        pool = db.all_concepts(track)
        if not pool:
            return None
        c = random.choice(pool)
    else:
        if session_left(track) <= 0:      # today's batch is done — don't serve more
            return None
        today = date.today().isoformat()
        # a failed card reschedules to interval 0 (= still due today); skip anything
        # already seen today so it can't loop, and let it come round tomorrow instead
        due = [c for c in db.due_concepts(track, today) if c.get("last_review") != today]
        if not due:
            return None
        c = due[0]
    card = db.get_active_card(track, c["id"]) or _make_and_stash(track, c)
    return {"concept_id": c["id"], "topic": c.get("topic") or "",
            "question": card["question"], "practice": practice}


def grade(track_cfg: dict, concept_id: int, answer: str, practice: bool = False) -> dict:
    """Grade the typed answer against the stashed card. In scheduled mode this
    reschedules the concept (SM-2); in practice mode it only gives feedback and
    leaves the schedule untouched, so unlimited daily redos don't corrupt spacing."""
    track = track_cfg["id"]
    card = db.get_active_card(track, concept_id)
    concept = db.get_concept(concept_id)
    if not card or not concept:
        return {"error": True}
    g = generate.grade_answer(card["question"], card["expected"], answer)
    quality = {"correct": 4, "partial": 3, "incorrect": 1}.get(g["verdict"], 1)
    if practice:
        nxt = "practice"
    elif g["verdict"] != "error":
        s = _sm2(concept, quality)
        db.update_concept(concept_id, s["ease"], s["interval"], s["reps"], s["lapses"], s["due"],
                          reviewed_on=date.today().isoformat())
        nxt = "today" if s["interval"] == 0 else f"+{s['interval']}d"
    else:
        nxt = "—"
    # keep the pre-rendered card; the nightly/manual rebuild refreshes wording before
    # the concept is next due (SM-2 pushes it ≥1 day out).
    return {"question": card["question"], "verdict": g["verdict"], "feedback": g["feedback"],
            "expected": card["expected"], "statement": concept["statement"],
            "your_answer": answer, "next_due": nxt, "practice": practice}


# ── seed deck: math foundations (his covered Ch.1 algebra + the weak spots) ──
_MATH_SEED = [
    ("Algebra", "Distributive property: a(b + c) = ab + ac"),
    ("Algebra", "FOIL / product of two binomials: (a + b)(c + d) = ac + ad + bc + bd"),
    ("Algebra", "Square of a sum: (a + b)^2 = a^2 + 2ab + b^2"),
    ("Algebra", "Square of a difference: (a - b)^2 = a^2 - 2ab + b^2"),
    ("Algebra", "Cube of a sum: (a + b)^3 = a^3 + 3a^2 b + 3a b^2 + b^3"),
    ("Algebra", "Difference of squares: a^2 - b^2 = (a + b)(a - b)"),
    ("Algebra", "Difference of cubes: a^3 - b^3 = (a - b)(a^2 + ab + b^2)"),
    ("Algebra", "Sum of cubes: a^3 + b^3 = (a + b)(a^2 - ab + b^2)"),
    ("Fractions", "Add fractions by putting them over a common denominator before combining numerators"),
    ("Fractions", "Divide by a fraction = multiply by its reciprocal: (a/b) / (c/d) = (a/b)(d/c)"),
    ("Fractions", "Simplify a rational expression by factoring numerator and denominator and cancelling common factors"),
    ("Fractions", "A complex/nested fraction is simplified by clearing the inner fractions (multiply through by the inner denominators)"),
    ("Equations", "Factor a quadratic ax^2+bx+c by finding two numbers that multiply to a*c and add to b"),
    ("Equations", "Solve a rational equation by multiplying through by the common denominator, then check for extraneous roots that make a denominator zero"),
]


def seed_math() -> int:
    today = date.today().isoformat()
    n = 0
    for topic, statement in _MATH_SEED:
        if db.add_concept("math", topic, statement, today):
            n += 1
    return n
