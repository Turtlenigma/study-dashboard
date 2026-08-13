"""Informatik (ETH C++) course track — weekly slides → generated exercises.

The TA's lecture/exercise slides live as PDFs, one per week. For a given week we
pull the slide TEXT (pdftotext) and the local LLM writes practice exercises from
that week's ACTUAL content — because the official graded exercises sit on ETH's
CodeExpert platform the student can't reach here. Flow: read the slides → solve
these. Graded by the same LLM grader as the math track.

Week 1 of a course can be flagged intro-only (pure orientation, no exercises).
Courses are declared in data/tracks/informatik{1,2}.json (informatik2 inactive).
"""
from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

import cpp_runner
import generate

DASH = Path(__file__).parent
TRACKS = Path("~/dashboard-data/data/tracks")
DATA = DASH / "data" / "informatik"


def load_course(course: str) -> dict | None:
    p = TRACKS / f"{course}.json"
    if not p.exists():
        return None
    return json.loads(p.read_text())


def courses() -> list[dict]:
    return [load_course(f.stem) for f in sorted(TRACKS.glob("informatik*.json"))]


def _slide_pdf(cfg: dict, week: int) -> Path:
    return Path(cfg["slides_dir"]) / cfg["slide_pattern"].format(n=week)


def slide_text(cfg: dict, week: int) -> str:
    pdf = _slide_pdf(cfg, week)
    if not pdf.exists():
        return ""
    try:
        out = subprocess.run(["pdftotext", "-layout", str(pdf), "-"],
                             capture_output=True, text=True, timeout=30).stdout
    except Exception:
        return ""
    lines = [l for l in out.splitlines() if l.strip() and "Julian Lotzer" not in l]
    return "\n".join(lines)


def week_title(cfg: dict, week: int) -> str:
    """The subtitle line of a week's deck (e.g. 'Integers, Integer Operations…')."""
    txt = slide_text(cfg, week)
    lines = txt.splitlines()
    for i, l in enumerate(lines):
        if re.search(r"Woche\s*%d\b" % week, l) and i + 1 < len(lines):
            t = lines[i + 1].strip()
            if t and "Website" not in t and "n.ethz" not in t:
                return t[:80]
    return ""


def _week_file(course: str, week: int) -> Path:
    return DATA / course / f"week{week}.json"


def get_week(course: str, week: int) -> dict | None:
    """The week file exactly as authored. `grade()` writes this back, so it must
    stay raw — display paths want `view_week()`, which applies the XP weighting."""
    p = _week_file(course, week)
    return json.loads(p.read_text()) if p.exists() else None


# ---- XP: difficulty-weighted, anchored to the field --------------------------
# The authored `xp` on an exercise ranks difficulty *within its week* (from the
# ETH XP index). It says nothing about depth, so a week-1 arithmetic expression
# priced the same as a week-11 linked list. DEPTH multiplies by how far into the
# course the material sits, so the curve pays for depth rather than for volume.
DEPTH = {1: 0.20, 2: 0.28, 3: 0.38, 4: 0.50, 5: 0.65, 6: 0.82,
         7: 1.00, 8: 1.20, 9: 1.40, 10: 1.65, 11: 1.90, 12: 2.20, 13: 2.20}

# The level ladder IS the band ladder — one tier per band, in the same order, so
# the two can never tell different stories about the same skill. The emblem shows
# the band letter; this page shows the name for the same rung.
BAND_TITLES = [("E", "Novice"), ("D", "Apprentice"), ("C", "Adept"),
               ("B", "Mage"), ("A", "Sorcerer"), ("S", "Archmage")]


def xp_of(ex: dict, week: int | None = None) -> int:
    """Difficulty-weighted XP for one exercise. Optional/in-class tasks are 0 XP
    by design and stay there."""
    base = ex.get("xp", 0)
    if not base:
        return 0
    return round(base * DEPTH.get(week if week is not None else ex.get("week"), 1.0))


def view_week(course: str, week: int) -> dict | None:
    """A week for display: every exercise's `xp` weighted by depth, `xp_total`
    recomputed over the required ones. Never written back to disk."""
    wk = get_week(course, week)
    if not wk:
        return None
    exs = [{**e, "xp": xp_of(e, week)} for e in wk.get("exercises", [])]
    return {**wk, "exercises": exs,
            "xp_total": sum(e["xp"] for e in exs if not e.get("optional"))}


LEVELS = [t for _, t in BAND_TITLES]
BANDS = [b for b, _ in BAND_TITLES]


SKILLS = Path("~/dashboard-data/data/skills")


def _all_exercises(course: str) -> dict[str, dict]:
    """{exercise_id: exercise} across every week file, with its week attached."""
    out: dict[str, dict] = {}
    for f in sorted(DATA.glob(f"{course}/week*.json")):
        wk = json.loads(f.read_text(encoding="utf-8"))
        for e in wk.get("exercises", []):
            out[e["id"]] = {**e, "week": wk["week"], "xp": xp_of(e, wk["week"])}
    return out


def _machine_gradable(ex: dict, specs: dict | None = None) -> bool:
    """True only if the grader can actually verify it by compiling and running.
    Two routes: a stdin/stdout example that `_parse_example` can read, or an
    authored harness spec. Everything else falls back to the LLM, which is a
    materially weaker source and must not be counted as the same evidence."""
    if ex.get("kind") != "write":
        return False
    if (specs or {}).get(ex["id"]):
        return True
    return _parse_example(ex.get("example", "") or "") is not None


def regions(course: str) -> list[dict]:
    """Concept regions over a course's exercises, with a state per region.

    Membership comes from data/skills/<domain>.json and is keyed on what an
    exercise *exercises*, not the week it is filed in — the ETH week order is a
    teaching sequence and the material contradicts it in two places (w6e4 needs
    week-7 recursion by its own text; the exam-tagged w9e5 / w10e3 are plain
    vector problems filed under Containers and Pointers). Prerequisite edges are
    used to compute availability and are never drawn."""
    path = SKILLS / "software.json"
    if not path.exists():
        return []
    cfg = json.loads(path.read_text(encoding="utf-8"))
    ex = _all_exercises(course)
    specs = _harness_specs(course)

    out, by_id = [], {}
    for r in cfg.get("regions", []):
        items = [ex[i] for i in r.get("exercises", []) if i in ex]
        required = [e for e in items if not e.get("optional")]
        done = [e for e in required if e.get("done")]
        rec = {
            "id": r["id"], "name": r["name"], "requires": r.get("requires", []),
            "total": len(required), "done": len(done),
            "verified": sum(1 for e in required if _machine_gradable(e, specs)),
            "exams": [e["id"] for e in items if "[Exam" in (e.get("title") or "")],
            "weeks": sorted({e["week"] for e in items}),
            "xp": sum(e.get("xp", 0) for e in required),
            "exercises": items,   # NOT "items" — Jinja resolves .items to the dict method
        }
        out.append(rec)
        by_id[r["id"]] = rec

    for r in out:                       # state needs every region's done-count first
        prereqs_met = all(by_id[p]["done"] == by_id[p]["total"]
                          for p in r["requires"] if p in by_id)
        if r["total"] and r["done"] == r["total"]:
            r["state"] = "demonstrated"
        elif r["done"]:
            r["state"] = "partial"
        elif prereqs_met:
            r["state"] = "available"
        else:
            r["state"] = "ahead"        # further out, not locked — nothing is gated
    return out


def band_thresholds(course: str = "informatik1") -> list[tuple[str, str, int]]:
    """(band, title, XP at which that band is COMPLETE), ascending.

    A band is a capability set, so you are at it once every region in it is done —
    the threshold is the cumulative weighted XP through that band. Bands above what
    the course covers (A = Informatik 2, S = beyond) get no threshold from here."""
    cfg = json.loads((SKILLS / "software.json").read_text(encoding="utf-8"))
    ex = _all_exercises(course)
    per: dict[str, int] = {}
    for r in cfg.get("regions", []):
        b = r.get("band")
        if not b:
            continue
        # _all_exercises already applied the depth weighting — weighting again here
        # would square it and push the thresholds past the course total.
        per[b] = per.get(b, 0) + sum(ex[i].get("xp", 0) for i in r.get("exercises", [])
                                     if i in ex and not ex[i].get("optional"))
    # `band_extra_nodes` (git, a debugger) belong to the band but deliberately carry
    # no XP here. This ladder is the COURSEWORK ladder: pricing them in would push
    # the top rung past the course total and make B unreachable by finishing the
    # course. The emblem's band fraction does count them — same band, wider set.
    out, run = [], 0
    for b, title in BAND_TITLES:
        if b not in per:
            break                       # course stops here; no honest threshold above it
        run += per[b]
        out.append((b, title, run))
    return out


def xp_level(xp: int, course: str = "informatik1") -> dict:
    """The rung he is on, named for the Informatik page and lettered for the emblem.
    Same ladder underneath, so the two surfaces can never disagree."""
    th = band_thresholds(course)
    # Your band is the one you are WORKING THROUGH — the first band not yet
    # complete. That is the emblem's convention ("E = where he is"), and it means
    # completing the whole course lands on B, which is what the spec says B is.
    cur = next((i for i, (_, _, at) in enumerate(th) if xp < at), len(th) - 1)
    maxed = xp >= th[-1][2]
    lo = th[cur - 1][2] if cur else 0
    span = th[cur][2] - lo
    into = max(0, xp - lo)
    nxt = th[cur + 1] if cur + 1 < len(th) else None
    return {
        "level": cur,
        "band": th[cur][0],
        "name": th[cur][1],
        "xp": xp,
        "into": into,
        "span": span,
        "at": th[cur][2],
        "remaining": 0 if maxed else max(0, th[cur][2] - xp),
        "next_name": nxt[1] if nxt else None,
        "next_band": nxt[0] if nxt else None,
        "pct": 100 if maxed else (round(into * 100 / span) if span else 0),
        "maxed": maxed,
        "ladder": [{"band": b, "title": t, "at": a, "reached": xp >= a} for b, t, a in th],
    }


def weeks(course: str) -> list[dict]:
    """Week list for the overview: number, title, status (intro/built/todo), count."""
    cfg = load_course(course) or {}
    n_weeks = cfg.get("weeks", 0)
    intro = cfg.get("week1_is_intro")
    out = []
    for w in range(1, n_weeks + 1):
        built = view_week(course, w)
        status = ("intro" if (w == 1 and intro) else
                  "built" if built else "todo")
        exs = (built or {}).get("exercises", [])
        required = [e for e in exs if not e.get("optional")]
        solved = sum(1 for e in required if e.get("done"))
        out.append({
            "n": w,
            "title": (built or {}).get("title") or week_title(cfg, w) or f"Week {w}",
            "status": status,
            "count": len(required),
            "solved": solved,
            "done": len(required) > 0 and solved == len(required),
            "xp_total": (built or {}).get("xp_total", 0),
            "xp_earned": sum(e.get("xp", 0) for e in exs if e.get("done")),
            "has_slides": _slide_pdf(cfg, w).exists(),
        })
    return out


_GEN_PROMPT = (
    "You are a teaching assistant writing practice exercises for ETH Zürich's "
    "Informatik I course (first-semester C++). This is WEEK {week}: {title}.\n"
    "Base the exercises ONLY on the concepts in these slide notes — do NOT use any "
    "C++ feature that hasn't been introduced yet:\n\n"
    "=== SLIDE NOTES ===\n{slides}\n=== END ===\n\n"
    "Write {n} short, self-contained exercises a student can solve on paper / in an "
    "editor after reading the slides. This is PRACTICE — at least HALF must be "
    "code-WRITING (the student writes C++), not just reading. MIX these kinds:\n"
    "- write: state a task, the student WRITES C++ code to do it (e.g. 'Write a program "
    "that reads two ints and prints their sum', 'Write a statement that …'). Put the "
    "expected reference code in the answer/solution, leave the code field empty.\n"
    "- complete: give a snippet with a blank/TODO, the student writes the missing line(s).\n"
    "- output: a small snippet, ask exactly what it prints.\n"
    "- eval: evaluate an expression / convert a number (decimal<->binary/hex).\n"
    "- concept: a short conceptual question.\n"
    "Aim ~half write/complete, the rest output/eval/concept. Real C++ in plain text "
    "(use \\n for newlines in code; std::cout, int, etc.). ONE concise reference answer + a "
    "one-line solution. Keep it small + by-hand; use ONLY constructs from this week.\n"
    'Reply with ONLY a JSON array: [{{"kind":"write|complete|output|eval|concept",'
    '"question":"...","code":"... or empty","answer":"...","solution":"..."}}]'
)


def build_week(course: str, week: int, n: int = 10) -> dict:
    """Read week's slides → LLM generates exercises → store. Returns the week dict."""
    cfg = load_course(course)
    if not cfg:
        raise ValueError(f"no course {course}")
    title = week_title(cfg, week) or f"Week {week}"
    slides = slide_text(cfg, week)
    if not slides:
        raise ValueError(f"no slide text for {course} week {week}")
    prompt = _GEN_PROMPT.format(week=week, title=title, slides=slides[:9000], n=n)
    data = None
    for attempt in range(3):
        try:
            resp = generate.LLM.chat.completions.create(
                model=generate.MODEL, messages=[{"role": "user", "content": prompt}],
                temperature=0.6 if attempt == 0 else 0.4, max_tokens=9000)
            msg = resp.choices[0].message
            raw = (msg.content or "").strip() or getattr(msg, "reasoning_content", "") or ""
            data = generate._extract_json(raw)
            if data:
                break
        except Exception:
            continue
    if not data:
        raise ValueError(f"generation failed for {course} week {week}")
    exercises = []
    for i, e in enumerate(data, 1):
        q = str(e.get("question", "")).strip()
        if not q:
            continue
        exercises.append({
            "id": f"w{week}e{i}",
            "kind": str(e.get("kind", "concept")).strip().lower(),
            "question": q,
            "code": str(e.get("code", "")).strip(),
            "answer": str(e.get("answer", "")).strip(),
            "solution": str(e.get("solution", "")).strip(),
        })
    out = {"course": course, "week": week, "title": title, "exercises": exercises}
    _week_file(course, week).parent.mkdir(parents=True, exist_ok=True)
    _week_file(course, week).write_text(json.dumps(out, indent=2))
    return out


def _parse_example(example: str) -> tuple[str, str] | None:
    m = re.search(r"Input:\s*\n(.*?)\n\s*Output:\s*\n(.*)", example or "", re.S)
    return (m.group(1), m.group(2)) if m else None


def _gen_test_inputs(ex: dict) -> list[str]:
    """Ask the LLM for extra stdin test inputs (inputs only — the reference
    binary computes the expected outputs, so the LLM never judges anything)."""
    prompt = (
        "A student solves this intro-C++ task (reads from stdin, prints to stdout):\n\n"
        f"{ex['question']}\n\nExample:\n{ex.get('example', '')}\n\n"
        "Give 4 ADDITIONAL diverse stdin test inputs for this task — include edge "
        "cases (zero, negative, boundary values) that are VALID for the task's "
        "stated input domain. Each input is the full stdin for one run, in the "
        "same format as the example input.\n"
        'Reply with ONLY a JSON array of strings, e.g. ["0", "-1", "42", "7"]'
    )
    try:
        resp = generate.LLM.chat.completions.create(
            model=generate.MODEL, messages=[{"role": "user", "content": prompt}],
            temperature=0.3, max_tokens=4096)
        msg = resp.choices[0].message
        raw = (msg.content or "").strip() or getattr(msg, "reasoning_content", "") or ""
        data = generate._extract_json(raw)
        return [str(x) for x in data if str(x).strip()][:6] if isinstance(data, list) else []
    except Exception:
        return []


def _harness_specs(course: str) -> dict:
    """{exercise_id: harness spec} for function-shaped exercises.

    Kept in the vault next to the other configs rather than in the week files,
    because the week files also hold his submitted answers and are not tracked."""
    p = SKILLS / f"{course}-harness.json"
    return json.loads(p.read_text(encoding="utf-8")).get("harness", {}) if p.exists() else {}


def _harness_program(spec: dict, code: str) -> str:
    """Assemble a runnable program from a student answer plus a harness spec.

    Exists because cpp_runner.wrap() puts any main-less snippet *inside* main —
    fine for statement fragments, fatal for definitions, since C++ has no nested
    functions. So an exercise like 'write a function maxi(a,b)' could never
    compile and always fell through to the LLM grader. Two shapes:

      call     — the answer is definitions. They go at file scope and a generated
                 main() exercises them, one case per line of expected output.
      fragment — the answer is statements. They go inside main, between a preamble
                 that declares the inputs the task assumes and an optional post
                 line that prints the result.
    """
    inc = cpp_runner.STD_INCLUDES + (spec.get("includes", "") or "")
    pre = spec.get("preamble", "") or ""
    if spec.get("kind") == "fragment":
        return (f"{inc}\nint main() {{\n{pre}\n{code}\n"
                f"{spec.get('post', '') or ''}\nreturn 0;\n}}\n")
    body = []
    for c in spec.get("cases", []):
        stmt = c.get("setup", "") or ""
        show = c.get("print")
        body.append("{ " + stmt +
                    (f' std::cout << ({show}) << "\\n";' if show else "") + " }")
    # helpers go AFTER the answer: a print-helper for a struct the student defines
    # (Dual, Complex, Node) cannot be declared before that struct exists.
    helpers = spec.get("helpers", "") or ""
    return (f"{inc}\n{pre}\n{code}\n{helpers}\nint main() {{\n"
            + "\n".join(body) + "\nreturn 0;\n}\n")


def _harness_expected(spec: dict) -> str:
    if spec.get("kind") == "fragment":
        return spec.get("expect", "")
    return "\n".join(str(c["expect"]) for c in spec.get("cases", []) if "expect" in c)


def _grade_by_harness(ex: dict, answer: str, spec: dict) -> dict | None:
    """Compile answer + generated main, run, compare to the expected transcript."""
    prog = _harness_program(spec, answer)
    binary, err = cpp_runner.compile_cpp(prog)
    if not binary:
        return {"verdict": "incorrect",
                "feedback": "Does not compile: " + err.split("\n")[0][:180]}
    r = cpp_runner.run_binary(binary, "")
    if r["timeout"]:
        return {"verdict": "incorrect", "feedback": "Timed out (infinite loop?)."}
    want = _harness_expected(spec)
    if spec.get("expect_exit_only"):        # e.g. Rule of Three: no observable value,
        if r["exit"] == 0:                  # the test is that it runs without crashing
            return {"verdict": "correct",
                    "feedback": "Compiled, ran and exited cleanly (no double free)."}
        return {"verdict": "incorrect",
                "feedback": f"Crashed or exited {r['exit']} — check your copy/destructor."}
    if cpp_runner.norm(r["out"]) == cpp_runner.norm(want):
        n = len(spec.get("cases", [])) or 1
        return {"verdict": "correct", "feedback": f"Compiled and passed all {n} cases."}
    return {"verdict": "incorrect",
            "feedback": (f"Expected {want.strip()[:70]!r}, "
                         f"got {r['out'].strip()[:70]!r}.")}


def _build_tests(ex: dict) -> list[dict]:
    """Test set for an exercise: the example I/O + LLM-generated inputs with
    expected outputs computed by RUNNING the reference solution. Cached on the
    exercise (ex['tests']) so regrades are instant and deterministic."""
    if ex.get("tests"):
        return ex["tests"]
    tests = []
    exio = _parse_example(ex.get("example", ""))
    if exio:
        tests.append({"input": exio[0], "expected": exio[1]})
    ref_bin, _ = cpp_runner.compile_cpp(ex.get("answer", ""))
    if ref_bin:
        # sanity: the reference must reproduce the example before it defines truth
        if exio:
            r = cpp_runner.run_binary(ref_bin, exio[0])
            if r["timeout"] or cpp_runner.norm(r["out"]) != cpp_runner.norm(exio[1]):
                ref_bin = None
    if ref_bin:
        for inp in _gen_test_inputs(ex):
            if any(t["input"] == inp for t in tests):
                continue
            r = cpp_runner.run_binary(ref_bin, inp)
            if not r["timeout"] and r["exit"] == 0 and r["out"].strip():
                tests.append({"input": inp, "expected": r["out"]})
    if tests:
        ex["tests"] = tests
    return tests


def _grade_by_running(ex: dict, answer: str) -> dict | None:
    """Deterministic grade for 'write' answers: compile the student's program and
    run it against the test set. Returns None when not applicable (no runnable
    test set) so the caller falls back to the LLM grader."""
    tests = _build_tests(ex)
    if not tests:
        return None
    binary, err = cpp_runner.compile_cpp(answer)
    if not binary:
        return {"verdict": "incorrect", "feedback": "Does not compile: " + err.split("\n")[0][:180]}
    passed, first_fail = 0, None
    for t in tests:
        r = cpp_runner.run_binary(binary, t["input"])
        if r["timeout"]:
            first_fail = first_fail or (t, "timed out (infinite loop?)")
        elif cpp_runner.norm(r["out"]) == cpp_runner.norm(t["expected"]):
            passed += 1
        else:
            first_fail = first_fail or (t, f"printed {r['out'].strip()[:60]!r}")
    if passed == len(tests):
        return {"verdict": "correct",
                "feedback": f"Compiled and passed all {len(tests)} test inputs."}
    t, what = first_fail
    return {"verdict": "partial" if passed else "incorrect",
            "feedback": (f"Passed {passed}/{len(tests)} tests. For input "
                         f"{t['input'].strip()!r}: {what}, expected {t['expected'].strip()[:60]!r}.")}


def grade(course: str, week: int, ex_id: str, answer: str) -> dict:
    wk = get_week(course, week)
    if not wk:
        return {"error": True}
    ex = next((e for e in wk["exercises"] if e["id"] == ex_id), None)
    if not ex:
        return {"error": True}
    g = None
    if ex.get("kind") == "write":
        spec = _harness_specs(course).get(ex_id)
        g = _grade_by_harness(ex, answer, spec) if spec else _grade_by_running(ex, answer)
    if g is None:
        prompt_q = " — ".join(x for x in (ex.get("title"), ex["question"]) if x)
        if ex.get("code"):
            prompt_q += "\n\n" + ex["code"]
        if ex.get("example"):
            prompt_q += "\n\nExample:\n" + ex["example"]
        reference = "\n".join(x for x in (ex.get("answer"), ex.get("solution")) if x)
        g = generate.grade_cpp(prompt_q, reference, answer)
    # Persist the attempt on the exercise itself so the graded state (and the
    # solution) survives a page reload / revisit, not just this one response.
    ex["your_answer"] = answer
    ex["verdict"] = g["verdict"]
    ex["feedback"] = g["feedback"]
    ex["done"] = g["verdict"] == "correct"
    _week_file(course, week).write_text(json.dumps(wk, indent=2))
    return {**ex, "xp": xp_of(ex, week)}   # raw on disk, weighted for the card
