"""Generate fresh, self-contained practice problems (with solutions) using the
local LLM (gpt-oss-20b via llama-server), taking real Braver exercises as style
inspiration. This replaces serving raw pool exercises — which referenced figures
and other problems and read as random out of the book's context.

Falls back to lightly-cleaned pool exercises if the LLM is unreachable, so the
drill never comes up empty.
"""
from __future__ import annotations

import json
import random
import re
import unicodedata
from pathlib import Path

from openai import OpenAI

LLM = OpenAI(base_url="http://localhost:8080/v1", api_key="sk-none")
MODEL = "Qwen3.6-35B-A3B-UD-Q3_K_M.gguf"

# Pre-baked store of synthetic problems (built by generate_pool.py) — the exam draws
# from here first so the local LLM rarely has to generate live (it mostly grades).
_STORE = Path("~/dashboard-data/data/precalc-generated.json")


def _chapter_title(pool: list[dict], chapter: int) -> str:
    for e in pool:
        if e["chapter"] == chapter and e.get("chapter_title"):
            return e["chapter_title"]
    return f"Chapter {chapter}"


def _chap_for_topic(scoped: list[dict], topic: str, default: int) -> int:
    """Tag a generated problem with the RIGHT chapter by matching its topic tag to a
    scoped section's label (so a 'Radicals' problem lands in Ch.2, not blanket-tagged
    the latest chapter). Falls back to the most-represented scoped chapter."""
    t = (topic or "").strip().lower()
    if t:
        for e in scoped:
            lab = (e.get("section_label") or e.get("section") or "").strip().lower()
            if lab and (lab in t or t in lab):
                return e["chapter"]
    return default


def _extract_obj(s: str) -> dict:
    s = re.sub(r"^```(?:json)?\s*", "", s.strip()).rstrip("`").strip()
    i, j = s.find("{"), s.rfind("}")
    return json.loads(s[i:j + 1])


# Closed taxonomy for mistake-pattern analytics. The grader picks ONE of these
# (off the final answer vs the reference) whenever an answer isn't fully correct,
# so recurring error types aggregate cleanly on the track page. "" when correct.
MISTAKE_TYPES = [
    "sign error",                  # dropped/flipped a minus
    "arithmetic slip",             # a numeric miscalculation
    "incomplete simplification",   # stopped early — more was still simplifiable
    "forgot/misapplied principle", # a rule that applied wasn't used, or used wrong
    "factoring error",             # mis-factored / didn't factor fully
    "fraction handling",           # common denominator, reciprocal, cancelling
    "distribution/expansion error",# bad expand of products/powers
    "extraneous root or domain",   # missed extraneous solution / domain restriction
    "conceptual misunderstanding", # the approach itself was wrong
    "other",
]


def grade_answer(problem: str, reference_solution: str, user_answer: str) -> dict:
    """Grade a student's typed answer against the reference with the local LLM,
    judging mathematical EQUIVALENCE (not string match). Returns
    {verdict: 'correct'|'partial'|'incorrect'|'error', feedback: str, error_type: str}.
    error_type is one of MISTAKE_TYPES when the answer isn't fully correct (inferred
    from the final answer vs the reference), else "" — it feeds the mistake-pattern
    analytics, not the flags/mastery."""
    ua = (user_answer or "").strip()
    if not ua:
        return {"verdict": "error", "feedback": "No answer entered — type one, or grade yourself.",
                "error_type": ""}
    types = ", ".join(MISTAKE_TYPES)
    prompt = (
        "You grade a student's answer to a precalculus problem. The student's FINAL answer is "
        "CORRECT if it is mathematically equivalent to the reference, even if written differently "
        "(e.g. 2(x^2-3)/x, (2x^2-6)/x and 2x-6/x are all equal; (2x-1)(4x^2+2x+1) equals 8x^3-1). "
        "Ignore formatting/notation; judge the math. 'partial' = right idea but incomplete or a "
        "minor error; 'incorrect' = wrong.\n"
        "If the answer is NOT fully correct, also classify the most likely MISTAKE as exactly one "
        f"of: {types}. (Infer it from how the final answer differs from the reference; pick the "
        "single best fit, 'incomplete simplification' if they stopped before fully simplifying, "
        "'other' if unclear.) If the answer is correct, mistake is \"\".\n\n"
        f"PROBLEM:\n{problem}\n\n"
        f"REFERENCE SOLUTION (authoritative):\n{reference_solution}\n\n"
        f"STUDENT ANSWER:\n{ua}\n\n"
        'Reply with ONLY JSON: {"verdict":"correct|partial|incorrect","feedback":"one short '
        'sentence","mistake":"one of the listed types or empty"}'
    )
    try:
        resp = LLM.chat.completions.create(
            model=MODEL, messages=[{"role": "user", "content": prompt}],
            temperature=0.1, max_tokens=6144)
        msg = resp.choices[0].message
        raw = (msg.content or "").strip() or getattr(msg, "reasoning_content", "") or ""
        obj = _extract_obj(raw)
        v = str(obj.get("verdict", "")).lower()
        if v not in ("correct", "partial", "incorrect"):
            v = "incorrect"
        mistake = str(obj.get("mistake", "")).strip().lower()
        if v == "correct" or mistake not in MISTAKE_TYPES:
            mistake = "" if v == "correct" else (mistake if mistake in MISTAKE_TYPES else "other")
        return {"verdict": v, "feedback": (obj.get("feedback") or "").strip()[:240],
                "error_type": mistake}
    except Exception:
        return {"verdict": "error", "feedback": "Couldn't auto-grade this one — use the manual buttons.",
                "error_type": ""}


def grade_cpp(question: str, reference: str, user_answer: str) -> dict:
    """Grade an intro-C++ answer (ETH Informatik 1). The answer may be predicted
    program OUTPUT, a short CONCEPT explanation, or C++ CODE the student wrote.
    Judges by meaning/correctness (not exact text). Returns {verdict, feedback}."""
    ua = (user_answer or "").strip()
    if not ua:
        return {"verdict": "error", "feedback": "No answer entered."}
    prompt = (
        "You grade a student's answer in an introductory C++ course (ETH Informatik 1). "
        "The answer may be a predicted program OUTPUT, a short CONCEPTUAL explanation, or "
        "C++ CODE the student wrote. Grade by MEANING and CORRECTNESS, not exact text:\n"
        "- output prediction: correct if it matches what the program actually prints "
        "(ignore trivial trailing whitespace/newline differences).\n"
        "- concept: correct if it captures the key idea (wording may differ).\n"
        "- CODE: correct if the student's code correctly accomplishes the task with valid "
        "C++ (logic is right; different variable names, spacing, or an equivalent construct "
        "are all fine — you read it, you don't compile it). 'partial' = close but a small "
        "bug or omission; 'incorrect' = wrong approach or won't work.\n\n"
        f"TASK / QUESTION:\n{question}\n\n"
        f"REFERENCE (a correct answer / solution):\n{reference}\n\n"
        f"STUDENT ANSWER:\n{ua}\n\n"
        'Reply with ONLY JSON: {"verdict":"correct|partial|incorrect","feedback":"one short sentence"}'
    )
    try:
        resp = LLM.chat.completions.create(
            model=MODEL, messages=[{"role": "user", "content": prompt}],
            temperature=0.1, max_tokens=6144)
        msg = resp.choices[0].message
        raw = (msg.content or "").strip() or getattr(msg, "reasoning_content", "") or ""
        obj = _extract_obj(raw)
        v = str(obj.get("verdict", "")).lower()
        if v not in ("correct", "partial", "incorrect"):
            v = "incorrect"
        return {"verdict": v, "feedback": (obj.get("feedback") or "").strip()[:240]}
    except Exception:
        return {"verdict": "error", "feedback": "Couldn't auto-grade this one."}


def generate_card(statement: str, topic: str, angle: str) -> dict:
    """Generate ONE fresh review card testing a concept from a given angle, with
    new wording each time (so the learner recalls the concept, not a phrasing).
    Returns {question, answer}. Falls back to a plain recall prompt if the LLM fails."""
    prompt = (
        "You write a single spaced-repetition flashcard that tests a concept.\n\n"
        f"CONCEPT: {statement}\n"
        f"TOPIC: {topic}\n"
        f"ANGLE for this card: {angle}\n\n"
        "CRITICAL — the QUESTION must NOT contain, restate, or imply the answer or its "
        "method; the student recalls it from memory (no giveaways like 'you know that "
        "(a+b)^2 = …, so…'). If the angle asks to DESCRIBE or STATE a method, ask it in "
        "ONE concise clause and name ONLY the problem/object — e.g. 'How do you factor "
        "ax^2+bx+c?' or 'How do you simplify (x^2-9)/(x-3)?'. NEVER name the technique "
        "itself in the question ('by factoring', 'using the reciprocal', 'by cancelling') "
        "— naming the method leaks the answer. If the angle asks to apply/compute, give a "
        "concrete instance ('Factor 6x^2+11x+3').\n"
        "Rules: one short, self-contained question with FRESH wording; a concise correct "
        "answer; plain-text math (x^2, (a+b)/c, sqrt(x)); no LaTeX/$. REAL numbers only — "
        "NEVER complex/imaginary numbers (no 'i'); a 'complex fraction' is a nested/compound "
        "fraction (fractions inside a fraction), NOT complex numbers.\n"
        "MENTAL-MATH ONLY — this card gets done while waiting in a line, no calculator. Keep "
        "every number small and the arithmetic doable in your head: any final numeric answer "
        "must stay small and clean (roughly under 100; NEVER a big computed result like "
        "12^5=248832 or 7^6=117649 or 6500). For exponent/power rules, LEAVE the answer in "
        "POWER form (6^2*6^3 = 6^5, (7^2)^3 = 7^6, (3*4)^5 = 12^5) — do NOT multiply it out "
        "to a big number. Prefer single-digit bases and small results; if computing an "
        "instance would give a big number, keep it symbolic or choose smaller numbers. "
        "Likewise NEVER ask to 'compute / evaluate / find the value of' a power that is large — "
        "ask to SIMPLIFY or REWRITE it instead (e.g. 'Simplify (7^2)^3' → 7^6; 'Rewrite (3*4)^5 "
        "as a product of powers' → 3^5*4^5). NEVER 'Compute (3*4)^5' or 'Compute (2^-3)^4'.\n"
        'Reply with ONLY JSON: {"question":"...","answer":"..."}'
    )
    for attempt in range(3):
        try:
            resp = LLM.chat.completions.create(
                model=MODEL, messages=[{"role": "user", "content": prompt}],
                temperature=0.8 if attempt == 0 else 0.5, max_tokens=1200)
            msg = resp.choices[0].message
            raw = (msg.content or "").strip() or getattr(msg, "reasoning_content", "") or ""
            obj = _extract_obj(raw)
            q = _plain_math(str(obj.get("question", "")).strip())
            a = _plain_math(str(obj.get("answer", "")).strip())
            if q and a and mental_friendly(a, q):
                return {"question": q, "answer": a}
        except Exception:
            continue
    # no calculator-free card after 3 tries → a clean "state the rule" card (always mental)
    return {"question": f"Recall and state this concept fully: {statement}", "answer": statement}


_COMPUTE_VERB = re.compile(r"\b(compute|evaluate|calculate|work out|value of)\b", re.I)
_POW_PROD = re.compile(r"\(\s*(\d+)\s*[*x×·]\s*(\d+)\s*\)\s*\^\s*\(?\s*(\d+)")
_POW_NUM = re.compile(r"(?<![\w^)])(\d+)\s*\^\s*\(?\s*(\d+)")


def _question_is_big_compute(question: str) -> bool:
    """A question that ASKS to compute/evaluate a power whose value blows up (≥1000)
    — e.g. 'Compute (3*4)^5'. The answer may be stored symbolically (12^5) and pass
    the answer check, but the task itself is calculator-territory."""
    q = question or ""
    if not _COMPUTE_VERB.search(q):
        return False
    for a, b, n in _POW_PROD.findall(q):
        try:
            if (int(a) * int(b)) ** int(n) >= 1000:
                return True
        except (ValueError, OverflowError):
            return True
    for base, n in _POW_NUM.findall(q):
        try:
            if int(base) ** int(n) >= 1000:
                return True
        except (ValueError, OverflowError):
            return True
    return False


def mental_friendly(answer: str, question: str = "") -> bool:
    """A card is mental-math fine (doable in a queue, no calculator) when neither
    side is calculator-territory: the ANSWER has no ≥4-digit computed value (117649,
    248832, 6500 — powers left symbolic like 6^5/7^6 pass), AND the QUESTION doesn't
    ask to compute/evaluate a power that blows up ('Compute (3*4)^5')."""
    if any(len(n) >= 4 for n in re.findall(r"\d+", answer or "")):
        return False
    return not _question_is_big_compute(question)


def extract_concepts(section_label: str, exercises: list[dict], k: int = 4) -> list[str]:
    """From a section's pool exercises, extract its key testable concepts as short
    self-contained statements (SRS concept fronts). Returns up to k statements.
    This is what turns 'I finished a section' into review cards, automatically."""
    if not exercises:
        return []
    sample = "\n".join("- " + (e.get("text") or "")[:200] for e in exercises[:8])
    prompt = (
        "List the KEY concepts/rules a student must know to do this precalculus section's "
        "exercises. Each concept = ONE short, self-contained statement (the kind a flashcard "
        "tests), e.g. 'Difference of squares: a^2 - b^2 = (a-b)(a+b)'. Give 2-4, no overlap.\n"
        f"SECTION: {section_label}\n"
        f"EXERCISES:\n{sample}\n\n"
        "REAL numbers only — no complex/imaginary numbers; 'complex fraction' = nested/compound "
        'fraction, not complex numbers. Plain-text math. Reply ONLY JSON: {"concepts":["...","..."]}'
    )
    try:
        resp = LLM.chat.completions.create(
            model=MODEL, messages=[{"role": "user", "content": prompt}],
            temperature=0.3, max_tokens=1200)
        m = resp.choices[0].message
        raw = (m.content or "").strip() or getattr(m, "reasoning_content", "") or ""
        obj = _extract_obj(raw)
        out = [_plain_math(str(s).strip()) for s in obj.get("concepts", []) if str(s).strip()]
        return out[:k]
    except Exception:
        return []


def judge_card(statement: str, question: str, answer: str) -> dict:
    """LLM-judge a flashcard for answer-leakage and well-formedness.
    Returns {leak: yes|no|?, quality: good|weak|bad|?}."""
    prompt = (
        "Review this flashcard.\n"
        f"CONCEPT it should test: {statement}\n"
        f"QUESTION shown to student: {question}\n"
        f"CORRECT ANSWER: {answer}\n\n"
        "1) LEAK — does the QUESTION give away or strongly imply the answer, so the "
        "student barely has to recall anything? yes/no\n"
        "2) QUALITY — clear, well-formed, non-redundant, genuinely tests the concept? "
        "good/weak/bad\n"
        'Reply ONLY JSON: {"leak":"yes|no","quality":"good|weak|bad"}'
    )
    try:
        resp = LLM.chat.completions.create(
            model=MODEL, messages=[{"role": "user", "content": prompt}],
            temperature=0.1, max_tokens=800)
        m = resp.choices[0].message
        raw = (m.content or "").strip() or getattr(m, "reasoning_content", "") or ""
        o = _extract_obj(raw)
        return {"leak": str(o.get("leak", "?")).lower(), "quality": str(o.get("quality", "?")).lower()}
    except Exception:
        return {"leak": "?", "quality": "?"}


def _extract_json(s: str) -> list[dict]:
    s = s.strip()
    s = re.sub(r"^```(json)?", "", s).strip()
    s = re.sub(r"```$", "", s).strip()
    i, j = s.find("["), s.rfind("]")
    return json.loads(s[i : j + 1])


def _desans(s: str) -> str:
    """Map Mathematical-Alphanumeric unicode (italic/bold math letters like 𝑏,𝑥)
    back to plain ASCII so questions render instead of becoming gibberish."""
    return ''.join(unicodedata.normalize('NFKC', c) if 0x1D400 <= ord(c) <= 0x1D7FF else c
                   for c in (s or ""))


def _exam_fit(e: dict) -> bool:
    """Whether a pool exercise is fit to serve as an exam/test question. Defaults
    True for not-yet-curated entries so nothing breaks before classification runs."""
    return e.get("exam_fit", True)


def _plain_math(s: str) -> str:
    """Safety net: normalize math-italic unicode + convert stray LaTeX to plain text."""
    if not s:
        return s
    s = _desans(s)
    s = re.sub(r"\\frac\s*\{([^{}]*)\}\s*\{([^{}]*)\}", r"(\1)/(\2)", s)
    s = re.sub(r"\\sqrt\s*\{([^{}]*)\}", r"sqrt(\1)", s)
    s = s.replace("\\times", "*").replace("\\cdot", "·").replace("\\div", "÷")
    s = s.replace("\\left", "").replace("\\right", "")
    s = re.sub(r"\\[()\[\]]", "", s)      # \( \) \[ \]
    s = s.replace("$", "").replace("\\,", " ")
    s = re.sub(r"\\[a-zA-Z]+", "", s)     # drop any remaining \command
    return s.strip()


def generate(scoped: list[dict], n: int = 5, prioritize: set | None = None,
             emphasize: set | None = None) -> list[dict]:
    """Return n problems generated in the spirit of the IN-SCOPE exercises only
    (scoped = your reading frontier, from study.studied_pool). `prioritize` = a set
    of 'chapter:section' slug ids (frontier UI red flags) and `emphasize` = a set of
    free-text topic labels (exam-derived weak topics); both bias the set toward those.
    Shape per problem: {id, chapter, section, difficulty, text, solution, generated}."""
    if not scoped:
        raise ValueError("empty scope")
    # Only ever draw exemplars from exam-fit exercises (clean, self-contained,
    # single-answer) so the generated set isn't styled on gibberish/discussion items.
    scoped = [e for e in scoped if _exam_fit(e)] or scoped
    prioritize = prioritize or set()
    emphasize = {e.strip() for e in (emphasize or set()) if e.strip()}
    chapters = sorted({e["chapter"] for e in scoped})
    weak_ex = [e for e in scoped if f"{e['chapter']}:{e['section']}" in prioritize
               or e.get("section_label", "") in emphasize]
    # bias the exemplars (and thus the generated set) toward weak sections/topics
    ex = random.sample(weak_ex, min(2, len(weak_ex))) if weak_ex else []
    rest = [e for e in scoped if e not in ex]
    ex += random.sample(rest, min(max(0, 4 - len(ex)), len(rest)))
    title = ", ".join(_chapter_title(scoped, c) for c in chapters)
    lines = "\n".join(f"- {e['text'][:240]}" for e in ex)
    weak_labels = sorted({e.get("section_label", e["section"]) for e in weak_ex} | emphasize)
    emphasis = (
        f"\nThe student is WEAK on these topics and must redo them until fluent — "
        f"weight the set toward them (at least half the problems): {', '.join(weak_labels)}.\n"
        if weak_labels else "")
    prompt = (
        'You are a precalculus problem author in the spirit of Seth Braver\'s rigorous '
        f'textbook "Precalculus Made Difficult". Topic area: {title}.\n'
        f"{emphasis}\n"
        f"Example exercises (style/difficulty reference only):\n{lines}\n\n"
        f"Write {n} NEW self-contained practice problems in the same spirit and difficulty range.\n"
        "Rules:\n"
        "- Each must be FULLY self-contained: NO references to figures, diagrams, 'the figure at right', "
        "or other exercises. A student can solve it with nothing but the text given.\n"
        "- Each has ONE clear final answer.\n"
        "- Give a concise but complete worked solution.\n"
        "- Use PLAIN-TEXT math only: fractions as (a)/(b) or a/b, powers as x^2, roots as sqrt(x), "
        "multiply as *. Do NOT use LaTeX, \\frac, backslashes, $ or \\( \\) delimiters.\n"
        "- REAL numbers only — NEVER use complex/imaginary numbers (no 'i'). A 'complex "
        "fraction' means a COMPOUND/NESTED fraction (a fraction containing fractions, e.g. "
        "(1/2 + 3/4)/(5/6)), NOT complex numbers.\n"
        '- Include a short "topic" tag (e.g. "Distributive Property", "Nested Fractions").\n'
        "Output ONLY a JSON array, no prose:\n"
        '[{"problem":"...","solution":"...","topic":"...","difficulty":"easy|medium|hard"}]'
    )
    from collections import Counter
    default_chap = Counter(e["chapter"] for e in scoped).most_common(1)[0][0]
    # The local model occasionally emits unparseable JSON or all-filtered output;
    # retry a couple of times before giving up to the (solution-less) fallback.
    out = []
    for attempt in range(3):
        try:
            resp = LLM.chat.completions.create(
                model=MODEL,
                messages=[{"role": "user", "content": prompt}],
                temperature=0.7 if attempt == 0 else 0.4,  # tighten on retry
                max_tokens=7000,
            )
            data = _extract_json(resp.choices[0].message.content)
        except Exception:
            continue
        cand = []
        for p in data:
            text = _plain_math(p.get("problem", "").strip())
            if not _looks_complete(text) or not _is_self_contained(text) or not _is_substantive(text):
                continue
            cand.append({
                "id": None,  # assigned after dedup
                "chapter": _chap_for_topic(scoped, p.get("topic", ""), default_chap),
                "section": p.get("topic", title)[:60],
                "difficulty": p.get("difficulty", "medium"),
                "text": text,
                "solution": _plain_math(p.get("solution", "").strip()),
                "generated": True,
            })
        out = _dedup(cand)
        if len(out) >= n:
            break
    out = out[:n]
    for idx, p in enumerate(out, 1):
        p["id"] = f"gen_{p['chapter']}_{idx}"
    if not out:
        raise ValueError("no problems parsed")
    return out


_CTX_PATTERNS = re.compile(
    r"\b(example|exercise|figure|diagram|above|below|the technique from|see ex\.?|as in ex\.?|following|preceding)",
    re.IGNORECASE,
)

def _is_self_contained(text: str) -> bool:
    return not _CTX_PATTERNS.search(text or "")


_FACTOR_TASK = re.compile(r"^\s*factor\b", re.IGNORECASE)
_LONE_LETTER = re.compile(r"(?<![A-Za-z])[A-Za-z](?![A-Za-z])")   # an isolated letter = a variable

def _is_substantive(text: str) -> bool:
    """Reject degenerate tasks like 'Factor 64 + 8 completely.' — a task-initial
    factoring problem with no variable anywhere is just arithmetic. The LLM
    occasionally instantiates the sum/difference-of-cubes template with pure
    numbers (caught on the 2026-07-06 exam: 'Factor 64 + 8', 'Factor 729 - 125').
    Only fires on texts *starting* with 'Factor' so 'solve … by factoring' and
    'by what factor …' stay untouched."""
    t = text or ""
    if not _FACTOR_TASK.search(t):
        return True
    return bool(_LONE_LETTER.search(t))


_BAD_DISPLAY = set("…‾⎯¯⏞⏟")   # ellipsis + overlines that break the math renderer

def _renders_clean(text: str) -> bool:
    """True if the text will typeset cleanly (no combining marks / overline-decimals /
    ellipses that the mathfmt parser can't handle and that look broken on the page)."""
    for c in (text or ""):
        if unicodedata.combining(c) or c in _BAD_DISPLAY:
            return False
    return True


def generate_from_concept(statement: str, topic: str, n: int = 8, chapter: int = 1) -> list[dict]:
    """Generate n self-contained exam problems that TEST a given concept (not styled on
    pool exemplars) — used to cover weak topics whose textbook exercises are all
    proofs/explanations, so there's no exam-fit pool material to draw from. Strict
    plain-ASCII math so it renders cleanly. Each problem carries a worked solution."""
    prompt = (
        f"You are a precalculus EXAM author. Write {n} NEW practice problems that directly "
        "TEST the concept below — concrete computational tasks a student solves with pen and "
        "paper.\n\n"
        f"CONCEPT: {statement}\nTOPIC: {topic}\n\n"
        "Rules for EACH problem:\n"
        "- fully self-contained: NO figures, diagrams, or references to other problems;\n"
        "- exactly ONE clear final answer (a number or an expression);\n"
        "- include a concise, correct worked solution;\n"
        "- PLAIN ASCII MATH ONLY: digits, letters, + - * / ^ ( ) = . , and sqrt(); fractions "
        "as (a)/(b) or a/b, powers as x^2, roots as sqrt(x), multiply as *. NO LaTeX, no $, no "
        "backslashes, and NO unicode math symbols at all (no x-cross, division-sign, squared-symbol, "
        "root-symbol, ellipsis, no repeating-decimal overbars);\n"
        "- REAL numbers only — never complex/imaginary; keep numbers reasonable.\n"
        "- vary the difficulty across the set.\n"
        'Output ONLY a JSON array: [{"problem":"...","solution":"...","difficulty":"easy|medium|hard"}]'
    )
    out = []
    for attempt in range(3):
        try:
            resp = LLM.chat.completions.create(
                model=MODEL, messages=[{"role": "user", "content": prompt}],
                temperature=0.7 if attempt == 0 else 0.4, max_tokens=7000)
            data = _extract_json(resp.choices[0].message.content)
        except Exception:
            continue
        cand = []
        for p in data:
            text = _plain_math(p.get("problem", "").strip())
            if not (_looks_complete(text) and _is_self_contained(text)
                    and _renders_clean(text) and _is_substantive(text)):
                continue
            if not text.isascii():
                continue
            sol = _plain_math(p.get("solution", "").strip())
            if len(sol) < 4:
                continue
            cand.append({"chapter": chapter, "section": topic,
                         "difficulty": p.get("difficulty", "medium"),
                         "text": text, "solution": sol, "generated": True})
        out = _dedup(cand)
        if len(out) >= n:
            break
    return out[:n]


def _looks_complete(text: str) -> bool:
    """Reject problems whose content didn't survive: too short, or ending in a
    colon/'these'/'the following' that implies a list or figure that's missing."""
    t = (text or "").strip()
    if len(t) < 25:
        return False
    if t.endswith((":", "…", "-")):
        return False
    return True


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").strip().lower())


def _dedup(problems: list[dict]) -> list[dict]:
    seen, out = set(), []
    for p in problems:
        k = _norm(p.get("text"))
        if k and k not in seen:
            seen.add(k)
            out.append(p)
    return out


def _generate_batched(scoped: list[dict], n: int, prioritize: set | None,
                      emphasize: set | None = None) -> list[dict]:
    """The local model emits reliable JSON only for small sets, so for big requests
    (exams: 12–20) generate in chunks of 5 and combine, deduped.

    Weak-topic weighting is CAPPED at ~half: roughly n/2 problems come from emphasized
    (weak-topic) chunks, the rest from broad chunks (emphasize off) that cover the whole
    studied scope. Without this the emphasis crowds out everything else (e.g. a Ch.1+Ch.2
    exam ending up all weak-fractions with zero exponents/radicals)."""
    has_emph = bool(prioritize) or bool(emphasize)
    weak_target = (n + 1) // 2 if has_emph else 0
    weak, broad, seen = [], [], set()

    def _collect(emph_on: bool) -> None:
        prio = prioritize if emph_on else None
        emph = emphasize if emph_on else None
        try:
            chunk = generate(scoped, 5, prio, emph)
        except Exception:
            return
        bucket = weak if emph_on else broad
        for p in chunk:
            k = _norm(p["text"])
            if k not in seen:
                seen.add(k); bucket.append(p)

    for _ in range(n // 5 + 5):           # extra passes for dedup shrinkage
        if len(weak) + len(broad) >= n and len(weak) >= min(weak_target, n - weak_target):
            break
        need_weak = len(weak) < weak_target
        need_broad = len(broad) < (n - weak_target)
        _collect(emph_on=need_weak and (not need_broad or len(weak) <= len(broad)))

    merged = (weak[:weak_target] + broad)[:n]
    if len(merged) < n:                   # top up from whichever bucket has extras
        merged += [p for p in weak[weak_target:] if p not in merged][: n - len(merged)]
    if len(merged) < max(3, n // 2):      # too few usable → let caller fall back
        raise ValueError("insufficient generated")
    for idx, p in enumerate(merged[:n], 1):
        p["id"] = f"gen_{p['chapter']}_{idx}"
    return merged[:n]


def _from_store(scoped: list[dict], n: int, prioritize: set, emphasize: set) -> list[dict]:
    """Draw up to n pre-baked synthetic problems whose (chapter, section-slug) is in
    the studied scope (so only learnt areas surface — same frontier the book pool uses).
    Weak sections/topics first. Returns [] if the store is missing/empty."""
    try:
        store = json.loads(_STORE.read_text())
        probs = store.get("problems", [])
    except (OSError, ValueError):
        return []
    in_scope = {(e["chapter"], e["section"]) for e in scoped}      # e["section"] = slug
    elig = [p for p in probs if (p["chapter"], p.get("section_slug")) in in_scope]
    weak = [p for p in elig
            if f"{p['chapter']}:{p.get('section_slug')}" in prioritize
            or p.get("section_label") in emphasize]
    rest = [p for p in elig if p not in weak]
    random.shuffle(weak); random.shuffle(rest)
    cap = (n + 1) // 2 if (prioritize or emphasize) else n   # cap weak at ~half for breadth
    ordered = weak[:cap] + rest + weak[cap:]
    seen, out = set(), []
    for p in ordered:
        k = _norm(p["text"])
        if k and k not in seen and _renders_clean(p["text"]) and _is_substantive(p["text"]):
            seen.add(k)
            out.append({"id": p["id"], "chapter": p["chapter"], "section": p["section"],
                        "difficulty": p.get("difficulty", "medium"),
                        "text": p["text"], "solution": p.get("solution", ""), "generated": True})
        if len(out) >= n:
            break
    return out


def _clean_pool(scoped: list[dict], n: int, prioritize: set) -> list[dict]:
    """Last-resort source: cleaned, exam-fit raw pool problems (no solutions), weak first.
    Only ever exam-fit — this is the path that once produced the gibberish exam."""
    fit = [e for e in scoped if _exam_fit(e)]
    clean = [e for e in fit
             if _is_self_contained(e.get("text", "")) and _looks_complete(e.get("text", ""))]
    clean = clean or [e for e in fit if _looks_complete(e.get("text", ""))] or fit or list(scoped)
    weak = [e for e in clean if f"{e['chapter']}:{e['section']}" in prioritize]
    rest = [e for e in clean if e not in weak]
    random.shuffle(weak); random.shuffle(rest)
    seen, out = set(), []
    for src in weak + rest:
        k = _norm(src.get("text"))
        if not k or k in seen:
            continue
        seen.add(k)
        out.append({"id": f"pool_{src['id']}", "chapter": src["chapter"],
                    "section": src["section_label"], "difficulty": src["difficulty"],
                    "text": _plain_math(src["text"]), "solution": "", "generated": False})
        if len(out) >= n:
            break
    return out


def generate_or_fallback(scoped: list[dict], n: int = 5, prioritize: set | None = None,
                         emphasize: set | None = None) -> list[dict]:
    """Assemble n problems. Order of sources (cheapest/most-reliable first):
      1. the pre-baked synthetic STORE (instant, vetted, has solutions) — no LLM;
      2. live LLM generation for any shortfall;
      3. cleaned exam-fit raw pool (no solutions) to top up if all else falls short.
    So the flaky local LLM rarely generates at exam time — it mostly grades."""
    prioritize = prioritize or set()
    emphasize = {e.strip() for e in (emphasize or set()) if e.strip()}
    out = _from_store(scoped, n, prioritize, emphasize)
    if len(out) >= n:
        return out[:n]
    need = n - len(out)
    try:
        gen = (_generate_batched(scoped, need, prioritize, emphasize) if need > 6
               else generate(scoped, need, prioritize, emphasize))
    except Exception:
        gen = []
    seen = {_norm(p["text"]) for p in out}
    for p in gen:
        if _norm(p["text"]) not in seen:
            seen.add(_norm(p["text"])); out.append(p)
    if len(out) < n:
        for p in _clean_pool(scoped, n, prioritize):
            if _norm(p["text"]) not in seen:
                seen.add(_norm(p["text"])); out.append(p)
            if len(out) >= n:
                break
    return out[:n]
