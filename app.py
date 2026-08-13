"""Personal Dashboard — FastAPI app.

Phase 0: a Tailscale-reachable home page that renders all tracks from their
vault JSON configs. Math is live (coverage from progress.json); the rest are
placeholder cards. Later phases add the drill, exam, generation, and readiness.

Run:  uvicorn app:app --host 0.0.0.0 --port 8090
Reach from any tailnet device:  http://localhost:8090
"""
from __future__ import annotations

from datetime import date, datetime
from pathlib import Path

from fastapi import FastAPI, Form, Request, WebSocket
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

import arithmetic
import cheatsheets
import db
import finance_data
import focus_note
import study
import exams
import chapter_review
import cpp_runner
import informatik
import mathfmt
import physical
import learning
import review
import roadmap
import skills
import tests
import tracks
import studytime

BASE = Path(__file__).parent
app = FastAPI(title="Personal Dashboard")


class VersionedStatic(StaticFiles):
    """Static files that can't go stale in a browser.

    Without a max-age, browsers fall back to heuristic caching and can hold an
    old style.css for hours — new CSS silently doesn't apply and the page looks
    broken. Templates link assets through `asset()`, which stamps a ?v= from the
    file's mtime+size, so a changed file is a different URL. Versioned URLs are
    then safe to cache forever; anything unversioned must revalidate.
    """

    def file_response(self, full_path, stat_result, scope, status_code=200):
        resp = super().file_response(full_path, stat_result, scope, status_code)
        versioned = b"v=" in scope.get("query_string", b"")
        resp.headers["cache-control"] = (
            "public, max-age=31536000, immutable" if versioned else "no-cache"
        )
        return resp


app.mount("/static", VersionedStatic(directory=BASE / "static"), name="static")


def asset(path: str) -> str:
    """/static/style.css -> /static/style.css?v=<mtime-size>. Stat per call so an
    edit shows up on the next reload without restarting the server."""
    try:
        st = (BASE / path.lstrip("/")).stat()
    except OSError:
        return path
    return f"{path}?v={int(st.st_mtime):x}{st.st_size:x}"


templates = Jinja2Templates(directory=BASE / "templates")
templates.env.filters["mathfmt"] = mathfmt.pretty  # √, superscripts, · at render
templates.env.globals["asset"] = asset


import math as _math
_ANG = [-90 + i * 60 for i in range(6)]


def _spoke(i: int, r: float, cx: float, cy: float):
    a = _math.radians(_ANG[i])
    return (round(cx + r * _math.cos(a), 1), round(cy + r * _math.sin(a), 1))


def _pts(r: float, cx: float, cy: float) -> str:
    return " ".join(f"{x},{y}" for x, y in (_spoke(i, r, cx, cy) for i in range(6)))


EXAM_PREP_SUBJECTS = [
    ("Mathematik", "math"),
    ("Physik",     "physics"),
    ("Chemie",     "chemistry"),
    ("Deutsch",    "german"),
    ("Englisch",   "english"),
    ("Biologie",   "biology"),
    ("Geschichte", "history"),
    ("Geographie", "geography"),
]


def _today_rows() -> list[dict]:
    """The three checkpoints of a day, as one column of pressable rows.

    Each row keeps the wiring its old full-size card had — the daily row still
    opens the SRS review that generates the cards, the exam row still opens the
    exam flow. Only the presentation collapsed. Uniform contract:
    label · cadence · done · sub · meta · link.
    """
    rows = []
    m = tracks.load_track("math")
    if m and m.get("status") == "active" and m.get("pool"):
        d = review.daily_status(m)
        rows.append({"label": "Daily cards", "cadence": "daily", "done": d["done"],
                     "sub": d["sub"], "meta": str(d["left"]) if d["left"] else "",
                     "link": d["link"]})
        e = exams.status(m)
        rows.append({"label": "Binding exam" if e["binding"] else "Weekly exam",
                     "cadence": "biweekly", "done": e["done"], "sub": e["sub"],
                     "meta": f"{e['total']} q" if e["total"] else "",
                     "link": e["link"]})
    p = physical.test_tile()
    rows.append({"label": p["label"], "cadence": "biweekly", "done": p["done"],
                 "sub": p["sub"], "meta": p["meta"], "link": p["link"]})
    return rows


def _exam_prep_data(math_track: dict) -> dict:
    math_mastery = learning.current_mastery(math_track)  # 0..1
    subject_mastery = {"math": math_mastery}  # others are 0 until activated
    subjects = []
    for name, tid in EXAM_PREP_SUBJECTS:
        t = tracks.load_track(tid)
        status = t.get("status", "inactive") if t else "inactive"
        m = subject_mastery.get(tid, 0.0)
        subjects.append({
            "name": name, "track": tid,
            "active": status == "active",
            "pct": round(m * 100, 1) if status == "active" else None,
        })
    n = len(EXAM_PREP_SUBJECTS)
    overall = round(sum(subject_mastery.get(tid, 0.0) for _, tid in EXAM_PREP_SUBJECTS) / n * 100, 1)
    target = 80
    active_count = sum(1 for s in subjects if s["active"])
    return {
        "subjects": subjects, "active": active_count, "total": n,
        "overall": overall, "target": target,
        "bar_pct": round(min(overall / target * 100, 100), 1),
    }


@app.get("/division", response_class=HTMLResponse)
def division(request: Request):
    return templates.TemplateResponse(
        request=request, name="division.html",
        context={"p": arithmetic.one(), "r": None,
                 "today": date.today().strftime("%a %d %b %Y")})


@app.post("/division/check", response_class=HTMLResponse)
def division_check(token: str = Form(""), answer: str = Form("")):
    r = arithmetic.check(token, answer)
    return HTMLResponse(
        templates.get_template("_division_problem.html").render(p=r, r=r))


@app.post("/division/next", response_class=HTMLResponse)
def division_next():
    return HTMLResponse(
        templates.get_template("_division_problem.html").render(
            p=arithmetic.one(), r=None))


@app.get("/", response_class=HTMLResponse)
def home(request: Request):
    math = tracks.load_track("math")
    body = tracks.load_track("body-recomp")
    # Arduino moved into the study row, so MAKING no longer exists as a section.
    arduino = next((t for t in (tracks.load_track(i) for i in tracks.SKILLS) if t), None)
    em = skills.emblem()          # rows carry their own next action
    rows = _today_rows()
    fin = finance_data.summary()
    # D12: the Physical row's meta carries the body evidence beside the verdict —
    # current weight + delta since baseline — instead of the battery count.
    body_meta = None
    if body and body.get("chart"):
        w = body["chart"]["summary"]["weight"]
        body_meta = "{:.1f} kg · {:+.1f}".format(w["current"], w["delta"])
    # D10: the learning curve seats on the desk home; the odometer hours are the
    # skills domain's calibrated career total, not just clocked sessions.
    learn = learning.summary(math) if math and math.get("pool") else None
    math_hours = next((d["at_hours"] for d in em["domains"] if d["id"] == "math"), 0)
    info_weeks = informatik.weeks("informatik1")
    info_solved = sum(wk["solved"] for wk in info_weeks)
    info_total = sum(wk["count"] for wk in info_weeks)
    # Warning items first, then the rest, then anything already ticked. A marker
    # buried in the middle of the list is not a marker. Done items show only on
    # their completion day (owner): visible today, gone tomorrow, tracked
    # forever in the data and managed on /finance.
    today_iso = date.today().isoformat()
    fin["todos"] = sorted(
        [t for t in fin["todos"]
         if not t["done"] or t.get("done_at") == today_iso],
        key=lambda t: (bool(t["done"]), not t.get("urgent")))
    return templates.TemplateResponse(
        request=request,
        name="home.html",
        context={
            "math":       math,
            "body":       body,
            "arduino":    arduino,
            "exam-prep": _exam_prep_data(math) if math else None,
            "today_rows": rows,
            "rows_done":  sum(1 for r in rows if r["done"]),
            "info1":      informatik.load_course("informatik1"),
            "studyweek":  studytime.week_blocks(),
            "pace":       studytime.pace_status(),
            "clock":      studytime.clock_state(),
            "subjects":   _STUDY_SUBJECTS,
            "today":      date.today().strftime("%a %d %b %Y"),
            # Every figure on the page is read at request time, so the render
            # clock IS the data's age — a stale tab is visible as a stale stamp.
            "updated":    datetime.now().strftime("%d %b %H:%M"),
            "fin":        fin,
            "urgent_open": any(t.get("urgent") and not t["done"] for t in fin["todos"]),
            "em":         em,
            "focus":      focus_note.get(),
            "body_meta":  body_meta,
            "learn":      learn,
            "math_hours": int(math_hours),
            "info_solved": info_solved,
            "info_total": info_total,
            "open_total": len(roadmap.frontier()),
            "spoke":      _spoke, "pts": _pts,
        },
    )


@app.get("/body", response_class=HTMLResponse)
def body_page(request: Request):
    """Weight-loss / body-recomposition progress page (divergence + raw charts)."""
    import json as _json
    bc = _json.loads(Path("~/dashboard-data/data/body-comp.json").read_text())
    return templates.TemplateResponse(
        request=request, name="body.html",
        context={"data": _json.dumps(bc["series"]), "summ": _json.dumps(bc["summary"]),
                 "today": date.today().strftime("%a %d %b %Y")})


# subjects offered in the study-time log form (track id -> label)
# Clock-in offers every domain he actually works in (owner, 2026-08-06), not
# only the Exam-Prep subjects. db.log_study takes any track string; the week
# chart colours by TRACK_DOMAIN.
_STUDY_SUBJECTS = [("math", "Math"), ("physics", "Physics"), ("chemistry", "Chemistry"),
                   ("biology", "Biology"), ("history", "History"), ("geography", "Geography"),
                   ("german", "German"), ("english", "English"),
                   ("informatik1", "C++ (Informatik)"),
                   ("arduino", "Arduino"), ("electronics", "Electronics"),
                   ("mandarin", "Mandarin"), ("building", "Building"),
                   ("gym", "Gym / physical"), ("other", "Other")]


@app.get("/study-time", response_class=HTMLResponse)
def study_time(request: Request):
    return templates.TemplateResponse(
        request=request, name="study_time.html",
        context={"ov": studytime.overview(), "subjects": _STUDY_SUBJECTS,
                 "today": date.today().strftime("%a %d %b %Y")})


@app.post("/study-time/log", response_class=HTMLResponse)
def study_time_log(request: Request, track: str = Form(...), minutes: int = Form(...),
                   chapter: str = Form(""), topic: str = Form(""),
                   note: str = Form(""), day: str = Form("")):
    ch = int(chapter) if chapter.strip().isdigit() else None
    if minutes > 0:
        db.log_study(track, ch, topic.strip(), minutes, note.strip(), day.strip() or None)
    return RedirectResponse(url="/study-time", status_code=303)


@app.post("/study-time/goal", response_class=HTMLResponse)
def study_time_goal(request: Request, goal: float = Form(...)):
    if goal > 0:
        studytime.set_weekly_goal(goal)
    return RedirectResponse(url="/study-time", status_code=303)


@app.post("/study-time/clock-in", response_class=HTMLResponse)
def study_clock_in(request: Request, track: str = Form("math"), chapter: str = Form(""),
                   topic: str = Form(""), next: str = Form("/study-time")):
    ch = int(chapter) if chapter.strip().isdigit() else None
    db.clock_in(track, ch, topic.strip())
    return RedirectResponse(url=next or "/study-time", status_code=303)


@app.post("/study-time/clock-out", response_class=HTMLResponse)
def study_clock_out(request: Request, next: str = Form("/study-time")):
    from datetime import datetime
    c = db.get_clock()
    if c:
        mins = int((datetime.now() - datetime.fromisoformat(c["start_ts"])).total_seconds() // 60)
        # guard a forgotten clock-out (e.g. across an overnight suspend): don't log a
        # runaway session — clear it and let him add the real time manually.
        if 0 < mins <= 720:
            db.log_study(c["track"], c["chapter"], c["topic"] or "", mins, "clocked")
        db.clock_clear()
    return RedirectResponse(url=next or "/study-time", status_code=303)


def _exam_ctx(request: Request, t: dict, exam: dict):
    return templates.TemplateResponse(
        request=request, name="exam.html",
        context={"t": t, "exam": exam, "today": date.today().strftime("%a %d %b %Y")})


@app.get("/track/{track_id}/exam", response_class=HTMLResponse)
def exam_view(request: Request, track_id: str):
    t = tracks.load_track(track_id)
    if not t or not t.get("pool"):
        return HTMLResponse("no exam for this track", status_code=404)
    return _exam_ctx(request, t, exams.exam_view(t))


@app.post("/track/{track_id}/exam/start", response_class=HTMLResponse)
def exam_start(request: Request, track_id: str):
    t = tracks.load_track(track_id)
    if not t or not t.get("pool"):
        return HTMLResponse("no exam for this track", status_code=404)
    return _exam_ctx(request, t, exams.start(t))


@app.post("/track/{track_id}/exam/submit", response_class=HTMLResponse)
async def exam_submit(request: Request, track_id: str):
    t = tracks.load_track(track_id)
    if not t or not t.get("pool"):
        return HTMLResponse("no exam for this track", status_code=404)
    form = await request.form()
    answers = {k[len("ans__"):]: v for k, v in form.items() if k.startswith("ans__")}
    return _exam_ctx(request, t, exams.submit(t, answers))


@app.post("/track/{track_id}/exam/retake", response_class=HTMLResponse)
def exam_retake(request: Request, track_id: str):
    t = tracks.load_track(track_id)
    if not t or not t.get("pool"):
        return HTMLResponse("no exam for this track", status_code=404)
    return _exam_ctx(request, t, exams.retake(t))


@app.get("/track/{track_id}/chapter-review", response_class=HTMLResponse)
def chapter_reviews_view(request: Request, track_id: str):
    t = tracks.load_track(track_id)
    if not t or not t.get("pool"):
        return HTMLResponse("no reviews for this track", status_code=404)
    return templates.TemplateResponse(
        request=request, name="chapter_reviews.html",
        context={"t": t, "chapters": chapter_review.studied_chapters(t),
                 "today": date.today().strftime("%a %d %b %Y")})


@app.get("/track/{track_id}/chapter-review/{ch}", response_class=HTMLResponse)
def chapter_review_view(request: Request, track_id: str, ch: int):
    t = tracks.load_track(track_id)
    if not t or not t.get("pool"):
        return HTMLResponse("no reviews for this track", status_code=404)
    return templates.TemplateResponse(
        request=request, name="chapter_review.html",
        context={"t": t, "rev": chapter_review.view(t, ch),
                 "today": date.today().strftime("%a %d %b %Y")})


@app.post("/track/{track_id}/chapter-review/{ch}/retake", response_class=HTMLResponse)
def chapter_review_retake(request: Request, track_id: str, ch: int):
    t = tracks.load_track(track_id)
    if not t or not t.get("pool"):
        return HTMLResponse("no reviews for this track", status_code=404)
    chapter_review.retake(t, ch)
    return templates.TemplateResponse(
        request=request, name="chapter_review.html",
        context={"t": t, "rev": chapter_review.view(t, ch),
                 "today": date.today().strftime("%a %d %b %Y")})


def _stale_review_notice(track_id: str, ch: int) -> HTMLResponse:
    """Returned when a problem id no longer matches the cached set (the review was
    regenerated under an open page). Tells the user to reload rather than 500-ing."""
    return HTMLResponse(
        '<div class="card" style="padding:1rem;border:1px solid #e0b341;background:#fff8e6">'
        '⟳ This review was refreshed with new questions, so this one can no longer be graded. '
        f'<a href="/track/{track_id}/chapter-review/{ch}" style="font-weight:600">Reload the review</a> '
        'to grade the current set.</div>')


@app.post("/track/{track_id}/chapter-review/{ch}/{problem_id}/grade", response_class=HTMLResponse)
def chapter_review_grade(request: Request, track_id: str, ch: int, problem_id: str,
                         answer: str = Form("")):
    t = tracks.load_track(track_id)
    if not t:
        return HTMLResponse("not found", status_code=404)
    try:
        p = chapter_review.grade(t, ch, problem_id, answer)
    except KeyError:
        return _stale_review_notice(track_id, ch)
    return templates.TemplateResponse(
        request=request, name="_exam_problem.html",
        context={"t": t, "p": p, "prefix": f"/track/{t['id']}/chapter-review/{ch}"})


@app.post("/track/{track_id}/chapter-review/{ch}/{problem_id}/{result}", response_class=HTMLResponse)
def chapter_review_mark(request: Request, track_id: str, ch: int, problem_id: str, result: str):
    t = tracks.load_track(track_id)
    if not t or result not in ("got", "missed"):
        return HTMLResponse("bad request", status_code=400)
    try:
        p = chapter_review.mark(t, ch, problem_id, result)
    except KeyError:
        return _stale_review_notice(track_id, ch)
    return templates.TemplateResponse(
        request=request, name="_exam_problem.html",
        context={"t": t, "p": p, "prefix": f"/track/{t['id']}/chapter-review/{ch}"})


@app.post("/track/{track_id}/exam/{problem_id}/{result}", response_class=HTMLResponse)
def exam_mark(request: Request, track_id: str, problem_id: str, result: str):
    t = tracks.load_track(track_id)
    if not t or result not in ("got", "missed"):
        return HTMLResponse("bad request", status_code=400)
    p = exams.mark(t, problem_id, result)
    return templates.TemplateResponse(
        request=request, name="_exam_problem.html", context={"t": t, "p": p},
    )


@app.post("/track/{track_id}/chapter/{idx}/toggle", response_class=HTMLResponse)
def chapter_toggle(request: Request, track_id: str, idx: int):
    t = tracks.load_track(track_id)
    if not t or not t.get("progress_source"):
        return HTMLResponse("not found", status_code=404)
    study.toggle_chapter(t, idx)
    t = tracks.load_track(track_id)
    if t.get("kind") == "skill":           # no pool, so no sections and no cards to seed
        return templates.TemplateResponse(
            request=request, name="_skill_map.html",
            context={"t": t, "skill_map": tracks.skill_map(t),
                     "skill_next": tracks.skill_next(t),
                     "skill_ms": tracks.skill_milestones(t)},
        )
    review.sync_concepts_async(t)          # new sections in scope → seed their SRS cards
    return templates.TemplateResponse(
        request=request, name="_coverage_map.html",
        context={"t": t, "coverage_map": study.coverage_map(t)},
    )


@app.post("/track/{track_id}/frontier/set/{n}", response_class=HTMLResponse)
def frontier_set(request: Request, track_id: str, n: int):
    t = tracks.load_track(track_id)
    if not t or not t.get("progress_source"):
        return HTMLResponse("not found", status_code=404)
    fr = study.set_frontier(t, n)
    review.sync_concepts_async(t)          # frontier advanced → seed newly-read sections
    return templates.TemplateResponse(request=request, name="_frontier.html",
                                      context={"t": t, "fr": fr})


@app.post("/track/{track_id}/section/{chapter}/{slug}/cycle", response_class=HTMLResponse)
def section_cycle(request: Request, track_id: str, chapter: int, slug: str):
    t = tracks.load_track(track_id)
    if not t or not t.get("progress_source"):
        return HTMLResponse("not found", status_code=404)
    fr = study.cycle_section(t, chapter, slug)
    review.sync_concepts_async(t)          # section unlocked → seed its SRS cards
    return templates.TemplateResponse(request=request, name="_frontier.html",
                                      context={"t": t, "fr": fr})


@app.post("/test/{kind}/toggle", response_class=HTMLResponse)
def test_toggle(request: Request, kind: str):
    if kind not in ("daily", "biweekly"):
        return HTMLResponse("unknown test", status_code=404)
    t = tests.toggle(kind)
    return templates.TemplateResponse(
        request=request, name="_test_tile.html", context={"t": t}
    )


@app.get("/roadmap", response_class=HTMLResponse)
def roadmap_view(request: Request):
    return templates.TemplateResponse(
        request=request, name="roadmap.html",
        context={"domains": roadmap.all_domains(), "front": roadmap.frontier(18),
                 "today": date.today().strftime("%a %d %b %Y")})


@app.get("/physical", response_class=HTMLResponse)
def physical_view(request: Request):
    return templates.TemplateResponse(
        request=request, name="physical.html",
        context={"p": physical.summary(), "iso_today": date.today().isoformat(),
                 "bands": physical.band_meanings(), "mat": physical.mat_time(),
                 "today": date.today().strftime("%a %d %b %Y")})


@app.post("/physical/mat")
async def physical_mat(request: Request):
    form = await request.form()
    try:
        hours = float((form.get("hours") or "1").strip() or 1)
    except ValueError:
        hours = 1.0
    if (form.get("discipline") or "").strip():
        physical.log_mat(day=(form.get("day") or "").strip(),
                         discipline=form.get("discipline") or "",
                         hours=hours, note=form.get("note") or "")
    return RedirectResponse(url="/physical", status_code=303)


@app.post("/physical/log")
async def physical_log(request: Request):
    form = await request.form()

    def num(k):
        v = (form.get(k) or "").strip()
        try:
            return float(v) if v else None
        except ValueError:
            return None

    ids = [c["id"] for c in physical.capacities() if not c.get("auto")]
    physical.record(day=(form.get("day") or "").strip(),
                    values={i: num(i) for i in ids},
                    bodyweight=num("bodyweight"),
                    note=form.get("note") or "")
    return RedirectResponse(url="/physical", status_code=303)


@app.get("/skills", response_class=HTMLResponse)
def skills_view(request: Request):
    """The Sunday page: Rothschild's mountains drawing — extent ghost, band
    ticks, the tiny reach fills. It answers "how big is each field, where are
    the camps, how early am I"; the home panel answers "where do I stand".
    Formerly hidden at /_skills_full, which nothing linked; the panel's caption
    links here now (D3)."""
    import math as _m
    R_ANG = [-90 + i * 60 for i in range(6)]        # vertex 0 at the top

    def spoke(i: int, r: float, cx: float, cy: float):
        a = _m.radians(R_ANG[i])
        return (round(cx + r * _m.cos(a), 1), round(cy + r * _m.sin(a), 1))

    def pts(r: float, cx: float, cy: float) -> str:
        return " ".join(f"{x},{y}" for x, y in (spoke(i, r, cx, cy) for i in range(6)))

    def reach_pts(domains, max_reach, R, cx, cy) -> str:
        # a domain at reach 0 sits at the centre — pure ghost, honest for a field
        # that exists and has not been entered
        return " ".join(
            "{},{}".format(*spoke(i, d["reach"] / max_reach * R, cx, cy))
            for i, d in enumerate(domains))

    em = skills.emblem()          # rows carry their own next action
    return templates.TemplateResponse(
        request=request, name="skills.html",
        context={"em": em, "spoke": spoke, "pts": pts, "reach_pts": reach_pts,
                 "open_total": len(roadmap.frontier()),
                 "today": date.today().strftime("%a %d %b %Y")})


@app.get("/skills/{domain}", response_class=HTMLResponse)
def skill_detail(request: Request, domain: str):
    d = next((x for x in skills.emblem()["domains"] if x["id"] == domain), None)
    if not d:
        return HTMLResponse("no such domain", status_code=404)
    r = roadmap.load(domain)
    open_nodes = ([c for reg in r["regions"] for c in reg["cells"]
                   if c["state"] == "open" and not reg.get("upstream")] if r else [])
    open_nodes.sort(key=lambda c: "EDCBA".index(c["band"][0]) if c.get("band") else 0,
                    reverse=True)
    return templates.TemplateResponse(
        request=request, name="skill_detail.html",
        context={"d": d, "open_nodes": open_nodes,
                 "today": date.today().strftime("%a %d %b %Y")})


@app.get("/track/{track_id}", response_class=HTMLResponse)
def track_view(request: Request, track_id: str):
    t = tracks.load_track(track_id)
    if not t:
        return HTMLResponse(f"<p>Unknown track: {track_id}</p>", status_code=404)
    ctx = {"t": t, "today": date.today().strftime("%a %d %b %Y")}
    # study tracks with a pool get a coverage map, frontier, flags, cards + exam weak-spots
    if t.get("kind") == "study" and t.get("pool") and t.get("status") == "active":
        ctx["coverage_map"] = study.coverage_map(t)
        ctx["learning"] = learning.summary(t)
        ctx["fr"] = study.frontier_state(t)
        ctx["consol"] = study.consolidation(t)
        ctx["srs"] = review.counts(track_id)
        # one routed answer per weak section (replaced WEAK SPOTS + MISTAKE PATTERNS)
        ctx["remediation"] = db.remediation(track_id)
    # skill tracks: a plain project checklist — no pool, no exam scope, no cards
    elif t.get("kind") == "skill" and t.get("progress_source"):
        ctx["skill_map"] = tracks.skill_map(t)
        ctx["skill_next"] = tracks.skill_next(t)
        ctx["skill_ms"] = tracks.skill_milestones(t)
    return templates.TemplateResponse(request=request, name="track.html", context=ctx)


@app.get("/track/{track_id}/review", response_class=HTMLResponse)
def review_view(request: Request, track_id: str, practice: int = 0):
    t = tracks.load_track(track_id)
    if not t:
        return HTMLResponse("not found", status_code=404)
    # don't generate here — the page renders instantly and pulls the first card via HTMX
    return templates.TemplateResponse(
        request=request, name="review.html",
        context={"t": t, "counts": review.counts(track_id), "practice": bool(practice),
                 "today": date.today().strftime("%a %d %b %Y")})


@app.get("/track/{track_id}/review/next", response_class=HTMLResponse)
def review_next(request: Request, track_id: str, practice: int = 0):
    t = tracks.load_track(track_id)
    if not t:
        return HTMLResponse("not found", status_code=404)
    return templates.TemplateResponse(request=request, name="_review_card.html",
                                      context={"t": t, "card": review.next_card(t, bool(practice)),
                                               "counts": review.counts(track_id)})


@app.post("/track/{track_id}/review/rebuild", response_class=HTMLResponse)
def review_rebuild(request: Request, track_id: str):
    t = tracks.load_track(track_id)
    if not t:
        return HTMLResponse("not found", status_code=404)
    n = review.counts(track_id)["total"]
    review.rebuild_async(t)
    return HTMLResponse(
        f'<span class="foot" style="color:#e8c98a">↻ regenerating {n} cards in the '
        f'background (~{max(1, n*2//1)}s)… reload to see the fresh wording.</span>')


@app.post("/track/{track_id}/review/{concept_id}/grade", response_class=HTMLResponse)
def review_grade(request: Request, track_id: str, concept_id: int,
                 answer: str = Form(""), practice: int = 0):
    t = tracks.load_track(track_id)
    if not t:
        return HTMLResponse("not found", status_code=404)
    g = review.grade(t, concept_id, answer, bool(practice))
    return templates.TemplateResponse(request=request, name="_review_card.html",
                                      context={"t": t, "graded": g,
                                               "counts": review.counts(track_id)})


@app.get("/informatik/{course}", response_class=HTMLResponse)
def informatik_overview(request: Request, course: str):
    c = informatik.load_course(course)
    if not c:
        return HTMLResponse("no such course", status_code=404)
    weeks = informatik.weeks(course)
    earned = sum(w["xp_earned"] for w in weeks)
    return templates.TemplateResponse(
        request=request, name="informatik.html",
        context={"c": c, "weeks": weeks, "level": informatik.xp_level(earned),
                 "regions": informatik.regions(course),
                 "today": date.today().strftime("%a %d %b %Y")})


@app.get("/informatik/{course}/week/{n}", response_class=HTMLResponse)
def informatik_week(request: Request, course: str, n: int):
    c = informatik.load_course(course)
    wk = informatik.view_week(course, n)
    if not c or not wk:
        return HTMLResponse("week not built yet", status_code=404)
    return templates.TemplateResponse(
        request=request, name="informatik_week.html",
        context={"c": c, "wk": wk, "course": course, "week": n,
                 "today": date.today().strftime("%a %d %b %Y")})


@app.get("/informatik/{course}/week/{n}/{ex_id}/card", response_class=HTMLResponse)
def informatik_card(request: Request, course: str, n: int, ex_id: str):
    wk = informatik.view_week(course, n)
    e = next((x for x in (wk or {}).get("exercises", []) if x["id"] == ex_id), None)
    if not e:
        return HTMLResponse("not found", status_code=404)
    return templates.TemplateResponse(request=request, name="_info_problem.html",
                                      context={"e": e, "g": None, "course": course, "week": n})


@app.post("/informatik/run", response_class=HTMLResponse)
def informatik_run(code: str = Form(""), stdin: str = Form(""), answer: str = Form("")):
    # one-shot fallback (curl/debug); the UI uses the interactive websocket below
    return HTMLResponse(cpp_runner.run_html(code or answer, stdin))


@app.websocket("/informatik/ws-run")
async def informatik_ws_run(ws: WebSocket):
    """Interactive run: client sends {"code": ...} once, then {"data": "line\n"}
    messages for stdin; server streams {"type":"out"|"error"|"exit", ...} back.
    The program runs on a pty so it behaves like a terminal (prompts appear as
    they're printed, input is consumed as it's typed)."""
    import asyncio, os as _os
    await ws.accept()
    loop = asyncio.get_event_loop()
    try:
        first = await asyncio.wait_for(ws.receive_json(), timeout=30)
    except Exception:
        await ws.close()
        return
    binary, err = await loop.run_in_executor(None, cpp_runner.compile_cpp,
                                             str(first.get("code", "")))
    if not binary:
        await ws.send_json({"type": "error", "data": "✗ does not compile:\n" + err})
        await ws.close()
        return
    master, proc = cpp_runner.spawn_interactive(binary)
    # tell the client the program is live — it may print nothing until it gets
    # input, and the UI must not sit on "compiling…" while cin waits
    await ws.send_json({"type": "start"})

    async def pump_out():
        while True:
            try:
                data = await loop.run_in_executor(None, _os.read, master, 4096)
            except OSError:      # pty closed on process exit
                break
            if not data:
                break
            await ws.send_json({"type": "out", "data": data.decode(errors="replace")})
        code = await loop.run_in_executor(None, proc.wait)
        await ws.send_json({"type": "exit", "code": code})

    async def pump_in():
        while True:              # ends via WebSocketDisconnect on client close
            msg = await ws.receive_json()
            _os.write(master, str(msg.get("data", "")).encode())

    tasks = {asyncio.create_task(pump_out()), asyncio.create_task(pump_in())}
    try:
        # 10-minute session cap so an abandoned tab can't leak processes forever
        _, pending = await asyncio.wait(tasks, timeout=600,
                                        return_when=asyncio.FIRST_COMPLETED)
        for t in pending:
            t.cancel()
    finally:
        try:
            proc.kill()
        except Exception:
            pass
        try:
            _os.close(master)
        except Exception:
            pass
        try:
            await ws.close()
        except Exception:
            pass


@app.post("/informatik/{course}/week/{n}/{ex_id}/grade", response_class=HTMLResponse)
def informatik_grade(request: Request, course: str, n: int, ex_id: str, answer: str = Form("")):
    g = informatik.grade(course, n, ex_id, answer)
    if g.get("error"):
        return HTMLResponse("not found", status_code=404)
    return templates.TemplateResponse(request=request, name="_info_problem.html",
                                      context={"e": g, "g": g, "course": course, "week": n})


@app.get("/finance", response_class=HTMLResponse)
def finance_page(request: Request):
    """Money lives on its own page — the home tile is just a summary + doorway."""
    return templates.TemplateResponse(
        request=request, name="finance.html",
        context={"fin": finance_data.summary(),
                 "today": date.today().strftime("%a %d %b %Y")})


@app.post("/finance/bill/{bill_id}/toggle")
def finance_bill_toggle(bill_id: str):
    finance_data.toggle_bill(bill_id)
    return RedirectResponse(url="/finance", status_code=303)


@app.post("/finance/debt/{debt_id}/toggle")
def finance_debt_toggle(debt_id: str):
    finance_data.toggle_debt(debt_id)
    return RedirectResponse(url="/finance", status_code=303)


@app.post("/finance/todo/{todo_id}/toggle")
def finance_todo_toggle(todo_id: str):
    finance_data.toggle_todo(todo_id)
    # the To do card lives on the home page now
    return RedirectResponse(url="/", status_code=303)


@app.post("/finance/savings/set")
def finance_savings_set(balance: float = Form(...)):
    finance_data.set_savings(balance)
    return RedirectResponse(url="/finance", status_code=303)


@app.post("/finance/fun/add")
def finance_fun_add(amount: float = Form(...), text: str = Form("")):
    finance_data.add_fun_entry(text, amount)
    return RedirectResponse(url="/finance", status_code=303)


@app.post("/finance/fun/delete/{idx}")
def finance_fun_delete(idx: int):
    finance_data.delete_fun_entry(idx)
    return RedirectResponse(url="/finance", status_code=303)


@app.get("/healthz", response_class=HTMLResponse)
def healthz():
    return "ok"


# ---------------------------------------------------------------- cheatsheets
# The second dashboard: Braver chapter cheatsheets at /cheats.

@app.get("/cheats", response_class=HTMLResponse)
def cheats_home(request: Request):
    return templates.TemplateResponse(
        request=request, name="cheatsheets_home.html",
        context={"books": cheatsheets.index()})


@app.get("/cheats/wall", response_class=HTMLResponse)
def cheats_wall(request: Request):
    return templates.TemplateResponse(
        request=request, name="cheatsheet_wall.html",
        context={"cards": cheatsheets.wall_cards()})


@app.get("/cheats/{slug}", response_class=HTMLResponse)
def cheats_page(request: Request, slug: str):
    sheet = cheatsheets.get(slug)
    if not sheet:
        return RedirectResponse(url="/cheats")
    return templates.TemplateResponse(
        request=request, name="cheatsheet_page.html", context=sheet)
