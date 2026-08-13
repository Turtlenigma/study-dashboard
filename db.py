"""SQLite store for the dashboard.

attempts     : one row per graded problem (exam grades; feeds mastery + weak-spots).
exam_sets/log: cached exam problem-sets + completion log.
coverage_log : per-day chapters-done count (the mastery curve).
concepts     : the SRS unit (SM-2 state); active_cards : pre-rendered review cards.
"""
from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import date
from pathlib import Path

DB = Path(__file__).parent / "dashboard.db"

# Per-track SRS deck cap (working-set size). When a deck is full, a new concept
# retires the single most-mastered card (longest interval) to make room; if nothing
# is mastered yet (all interval 0), the new card is simply not added until review
# graduates some. Absent track = uncapped. Editable knob — raise/lower freely.
DECK_CAP = {"math": 22}


@contextmanager
def _conn():
    """Open a connection, commit on clean exit, and ALWAYS close it. The connection
    MUST be closed (not just transaction-managed) or fds leak — `with sqlite3.connect()`
    only manages the transaction, leaving the connection open until GC, which under the
    threadpool piled up to the 1024-fd limit and broke every query with 'unable to open
    database file'. This context manager closes every time."""
    c = sqlite3.connect(DB, timeout=10)
    c.row_factory = sqlite3.Row
    # WAL so a background deck rebuild (build_deck writes a card per concept) never
    # blocks a foreground read — pre-WAL, the home page's counts() read would hang on
    # the writer's lock and the whole single-worker dashboard froze. busy_timeout makes
    # any residual contention wait-then-retry instead of erroring.
    c.execute("PRAGMA journal_mode=WAL")
    c.execute("PRAGMA busy_timeout=10000")
    try:
        yield c
        c.commit()
    except Exception:
        c.rollback()
        raise
    finally:
        c.close()


def init() -> None:
    with _conn() as c:
        c.executescript(
            """
            CREATE TABLE IF NOT EXISTS attempts (
                id         INTEGER PRIMARY KEY,
                ts         TEXT NOT NULL,
                day        TEXT NOT NULL,
                track      TEXT NOT NULL,
                problem_id TEXT NOT NULL,
                chapter    INTEGER,
                section    TEXT,
                result     TEXT NOT NULL CHECK (result IN ('got','missed'))
            );
            CREATE TABLE IF NOT EXISTS coverage_log (
                day        TEXT NOT NULL,
                track      TEXT NOT NULL,
                done_count INTEGER NOT NULL,
                PRIMARY KEY (day, track)
            );
            CREATE TABLE IF NOT EXISTS exam_sets (
                week     TEXT NOT NULL,
                track    TEXT NOT NULL,
                binding  INTEGER NOT NULL,
                problems TEXT NOT NULL,
                PRIMARY KEY (week, track)
            );
            CREATE TABLE IF NOT EXISTS exam_log (
                week    TEXT NOT NULL,
                track   TEXT NOT NULL,
                binding INTEGER NOT NULL,
                got     INTEGER NOT NULL,
                total   INTEGER NOT NULL,
                ts      TEXT NOT NULL,
                PRIMARY KEY (week, track)
            );
            -- exam sitting clock: started on "Start", stopped on "Submit".
            -- seconds = the timed duration of the whole exam (the headline metric).
            CREATE TABLE IF NOT EXISTS exam_timing (
                week         TEXT NOT NULL,
                track        TEXT NOT NULL,
                started_at   TEXT,
                completed_at TEXT,
                seconds      INTEGER,
                PRIMARY KEY (week, track)
            );
            -- spaced-repetition: the CONCEPT is the scheduled unit (SM-2 state);
            -- the card is generated fresh each review (never the same wording).
            CREATE TABLE IF NOT EXISTS concepts (
                id        INTEGER PRIMARY KEY,
                track     TEXT NOT NULL,
                topic     TEXT,
                statement TEXT NOT NULL,
                ease      REAL    DEFAULT 2.5,
                interval  INTEGER DEFAULT 0,
                reps      INTEGER DEFAULT 0,
                lapses    INTEGER DEFAULT 0,
                due       TEXT,
                created   TEXT,
                last_review TEXT          -- day of the last graded review (daily cap)
            );
            -- the in-flight card (question + expected answer) between show and grade,
            -- so the answer is never exposed in the page DOM.
            CREATE TABLE IF NOT EXISTS active_cards (
                track      TEXT NOT NULL,
                concept_id INTEGER NOT NULL,
                question   TEXT,
                expected   TEXT,
                angle      TEXT,
                ts         TEXT,
                PRIMARY KEY (track, concept_id)
            );
            -- formative mistake-type analytics from graded written answers (exams +
            -- chapter reviews). Separate from `attempts` on purpose: it never feeds the
            -- weak-topic flags or the mastery model — it just profiles recurring errors.
            CREATE TABLE IF NOT EXISTS mistakes (
                id         INTEGER PRIMARY KEY,
                ts         TEXT NOT NULL,
                day        TEXT NOT NULL,
                track      TEXT NOT NULL,
                source     TEXT NOT NULL,      -- 'exam' | 'chapter-review'
                problem_id TEXT,
                chapter    INTEGER,
                section    TEXT,
                verdict    TEXT,               -- 'partial' | 'incorrect'
                error_type TEXT NOT NULL
            );
            -- study-time log: one row per study session, for week-by-week investment
            -- tracking and estimate-vs-actual per chapter/topic.
            CREATE TABLE IF NOT EXISTS study_sessions (
                id      INTEGER PRIMARY KEY,
                ts      TEXT NOT NULL,
                day     TEXT NOT NULL,
                track   TEXT NOT NULL,
                chapter INTEGER,
                topic   TEXT,
                minutes INTEGER NOT NULL,
                note    TEXT
            );
            -- a single running stopwatch (one row, id=1) for one-click clock-in/out.
            CREATE TABLE IF NOT EXISTS study_clock (
                id       INTEGER PRIMARY KEY CHECK (id = 1),
                start_ts TEXT NOT NULL,
                track    TEXT NOT NULL,
                chapter  INTEGER,
                topic    TEXT
            );
            """
        )
        # --- migrations for DBs created before a column existed ---
        cols = {r["name"] for r in c.execute("PRAGMA table_info(concepts)")}
        if "last_review" not in cols:
            c.execute("ALTER TABLE concepts ADD COLUMN last_review TEXT")


def record(track: str, problem_id: str, chapter: int | None, section: str, result: str) -> None:
    from datetime import datetime
    now = datetime.now()
    rec = {
        "ts": now.isoformat(timespec="seconds"), "day": now.date().isoformat(),
        "track": track, "problem_id": problem_id, "chapter": chapter,
        "section": section, "result": result,
    }
    with _conn() as c:
        c.execute(
            "INSERT INTO attempts (ts, day, track, problem_id, chapter, section, result) "
            "VALUES (?,?,?,?,?,?,?)",
            (rec["ts"], rec["day"], track, problem_id, chapter, section, result),
        )


def get_exam(week: str, track: str) -> tuple[list[dict], bool] | None:
    with _conn() as c:
        row = c.execute(
            "SELECT problems, binding FROM exam_sets WHERE week=? AND track=?", (week, track)
        ).fetchone()
    return (json.loads(row["problems"]), bool(row["binding"])) if row else None


def save_exam(week: str, track: str, binding: bool, problems: list[dict]) -> None:
    with _conn() as c:
        c.execute(
            "INSERT OR REPLACE INTO exam_sets (week, track, binding, problems) VALUES (?,?,?,?)",
            (week, track, int(binding), json.dumps(problems)),
        )


def latest_results(track: str, problem_ids: list[str]) -> dict[str, str]:
    if not problem_ids:
        return {}
    q = ",".join("?" * len(problem_ids))
    with _conn() as c:
        rows = c.execute(
            f"SELECT problem_id, result FROM attempts WHERE track=? AND problem_id IN ({q}) ORDER BY id",
            (track, *problem_ids),
        ).fetchall()
    return {r["problem_id"]: r["result"] for r in rows}


def log_exam(week: str, track: str, binding: bool, got: int, total: int) -> None:
    from datetime import datetime
    with _conn() as c:
        c.execute(
            "INSERT OR REPLACE INTO exam_log (week, track, binding, got, total, ts) VALUES (?,?,?,?,?,?)",
            (week, track, int(binding), got, total, datetime.now().isoformat(timespec="seconds")),
        )


# ── exam sitting clock ───────────────────────────────────────────────────────

def exam_start(week: str, track: str) -> str:
    """Stamp the start of the sitting (once). Returns the started_at in use — if the
    exam was already started, keeps the original stamp (reload-safe)."""
    from datetime import datetime
    now = datetime.now().isoformat(timespec="seconds")
    with _conn() as c:
        c.execute("INSERT OR IGNORE INTO exam_timing (week, track, started_at) VALUES (?,?,?)",
                  (week, track, now))
        c.execute("UPDATE exam_timing SET started_at=? WHERE week=? AND track=? AND started_at IS NULL",
                  (now, week, track))
        row = c.execute("SELECT started_at FROM exam_timing WHERE week=? AND track=?",
                        (week, track)).fetchone()
    return row["started_at"] if row else now


def exam_finish(week: str, track: str) -> int | None:
    """Stop the clock: record completed_at + elapsed seconds (once). Returns seconds."""
    from datetime import datetime
    with _conn() as c:
        row = c.execute("SELECT started_at, completed_at, seconds FROM exam_timing "
                        "WHERE week=? AND track=?", (week, track)).fetchone()
        if not row or not row["started_at"]:
            return None
        if row["completed_at"]:
            return row["seconds"]
        now = datetime.now()
        secs = int((now - datetime.fromisoformat(row["started_at"])).total_seconds())
        c.execute("UPDATE exam_timing SET completed_at=?, seconds=? WHERE week=? AND track=?",
                  (now.isoformat(timespec="seconds"), secs, week, track))
    return secs


def get_exam_timing(week: str, track: str) -> dict | None:
    with _conn() as c:
        row = c.execute("SELECT started_at, completed_at, seconds FROM exam_timing "
                        "WHERE week=? AND track=?", (week, track)).fetchone()
    return dict(row) if row else None


def reset_exam_timing(week: str, track: str) -> None:
    with _conn() as c:
        c.execute("DELETE FROM exam_timing WHERE week=? AND track=?", (week, track))


def exam_log_history(track: str) -> list[dict]:
    with _conn() as c:
        rows = c.execute(
            "SELECT week, binding, got, total, ts FROM exam_log WHERE track=? ORDER BY week", (track,)
        ).fetchall()
    return [dict(r) for r in rows]


# Re-grades are append-only, so a problem graded twice in a day has two rows.
# This subquery keeps only the LATEST grade per (track, day, problem_id), so the
# learning model and weak-spots count each problem once (its final verdict).
_DEDUP = """
    SELECT a.* FROM attempts a
    WHERE a.id = (SELECT MAX(b.id) FROM attempts b
                  WHERE b.track=a.track AND b.day=a.day AND b.problem_id=a.problem_id)
"""


def attempts_history(track: str) -> list[dict]:
    """All attempts for a track, oldest first — feeds the learning model.
    Deduped to the latest grade per (day, problem_id) so re-grades don't double-count."""
    with _conn() as c:
        rows = c.execute(
            f"SELECT day, chapter, section, result FROM ({_DEDUP}) WHERE track=? ORDER BY id",
            (track,),
        ).fetchall()
    return [dict(r) for r in rows]


def log_coverage(track: str, day: str, done_count: int,
                 done_keys: list[str] | None = None) -> None:
    """Record today's completed topics (so the learning curve can reflect coverage
    growth over time, the main driver of mastery). done_keys names *which* topics —
    a count alone forces readers to assume the done set is a prefix of the topic
    list, which breaks the moment a topic is completed out of order."""
    with _conn() as c:
        _ensure_done_keys(c)
        c.execute(
            "INSERT OR REPLACE INTO coverage_log (day, track, done_count, done_keys) "
            "VALUES (?,?,?,?)",
            (day, track, done_count, json.dumps(done_keys) if done_keys else None),
        )


def _ensure_done_keys(c) -> None:
    """Additive migration — rows written before 2026-08-05 have no done_keys."""
    cols = {r["name"] for r in c.execute("PRAGMA table_info(coverage_log)")}
    if "done_keys" not in cols:
        c.execute("ALTER TABLE coverage_log ADD COLUMN done_keys TEXT")


def coverage_history(track: str) -> list[dict]:
    with _conn() as c:
        _ensure_done_keys(c)
        rows = c.execute(
            "SELECT day, done_count, done_keys FROM coverage_log WHERE track=? ORDER BY day",
            (track,),
        ).fetchall()
    return [dict(r) for r in rows]


def weak_spots(track: str, limit: int = 6) -> list[dict]:
    """Sections with the most misses, worst first — EXAM results only (the drill is
    deprecated; flags/weak-signal come from exams, not drill performance)."""
    with _conn() as c:
        rows = c.execute(
            f"""
            SELECT section,
                   SUM(result='missed') AS misses,
                   COUNT(*)             AS total
            FROM ({_DEDUP}) WHERE track=? AND section IS NOT NULL
                                  AND problem_id LIKE 'exam_%'
            GROUP BY section HAVING misses > 0
            ORDER BY misses DESC, total DESC LIMIT ?
            """,
            (track, limit),
        ).fetchall()
    return [{"section": r["section"], "misses": r["misses"], "total": r["total"]} for r in rows]


# Two kinds of wrongness, two different remedies. An execution error means the idea
# is understood and the hands are unreliable — the fix is careful volume. An
# understanding error means more reps entrench the mistake — the fix is re-reading
# the section and putting the rule in the SRS deck. "other" routes nowhere.
EXECUTION_ERRORS = {
    "arithmetic slip", "sign error", "distribution/expansion error",
    "fraction handling", "incomplete simplification", "factoring error",
}
UNDERSTANDING_ERRORS = {
    "conceptual misunderstanding", "forgot/misapplied principle",
    "extraneous root or domain",
}


def remediation(track: str, limit: int = 6) -> list[dict]:
    """Weak sections joined to *why* they're weak, so the page can say what to do
    rather than only what went wrong. Merges the old WEAK SPOTS (which section) and
    MISTAKE PATTERNS (which error type) into one routed answer per section."""
    spots = weak_spots(track, limit)
    if not spots:
        return []
    with _conn() as c:
        rows = c.execute(
            "SELECT section, error_type, COUNT(*) n FROM mistakes "
            "WHERE track=? AND section IS NOT NULL GROUP BY section, error_type",
            (track,)).fetchall()
    by_section: dict[str, dict[str, int]] = {}
    for r in rows:
        by_section.setdefault(r["section"], {})[r["error_type"]] = r["n"]

    out = []
    for s in spots:
        errs = by_section.get(s["section"], {})
        ex = sum(n for e, n in errs.items() if e in EXECUTION_ERRORS)
        un = sum(n for e, n in errs.items() if e in UNDERSTANDING_ERRORS)
        top = max(errs, key=errs.get) if errs else None
        if not errs or ex == un == 0:
            mode, why = "unknown", "no error type tagged yet"
        elif un > ex:
            mode, why = "reteach", "the approach itself is off — reps would entrench it"
        elif ex > un:
            mode, why = "drill", "you know it; execution is unreliable"
        else:
            mode, why = "mixed", "both execution slips and approach errors"
        out.append({**s, "errors": errs, "top_error": top, "execution": ex,
                    "understanding": un, "mode": mode, "why": why})
    return out


# ── mistake-pattern analytics (formative; not flags/mastery) ─────────────────

def record_mistake(track: str, source: str, problem_id: str, chapter: int | None,
                   section: str | None, verdict: str, error_type: str) -> None:
    """Log one classified mistake from a graded written answer. Append-only.
    Skips empty error types (e.g. correct answers)."""
    if not error_type:
        return
    from datetime import datetime
    now = datetime.now()
    rec = {"ts": now.isoformat(timespec="seconds"), "day": now.date().isoformat(),
           "track": track, "source": source, "problem_id": problem_id,
           "chapter": chapter, "section": section, "verdict": verdict,
           "error_type": error_type}
    with _conn() as c:
        c.execute(
            "INSERT INTO mistakes (ts, day, track, source, problem_id, chapter, section, "
            "verdict, error_type) VALUES (?,?,?,?,?,?,?,?,?)",
            (rec["ts"], rec["day"], track, source, problem_id, chapter, section,
             verdict, error_type),
        )


def mistake_patterns(track: str, limit: int = 8) -> dict:
    """Recurring error types for a track, worst first — the formative error profile.
    Returns {total, types:[{error_type, count, last_day}], recent:[{...}]}."""
    with _conn() as c:
        total = c.execute("SELECT COUNT(*) n FROM mistakes WHERE track=?", (track,)).fetchone()["n"]
        types = c.execute(
            "SELECT error_type, COUNT(*) AS count, MAX(day) AS last_day "
            "FROM mistakes WHERE track=? GROUP BY error_type ORDER BY count DESC, last_day DESC "
            "LIMIT ?", (track, limit)).fetchall()
        recent = c.execute(
            "SELECT day, source, chapter, section, error_type, verdict "
            "FROM mistakes WHERE track=? ORDER BY id DESC LIMIT 6", (track,)).fetchall()
    return {"total": total,
            "types": [dict(r) for r in types],
            "recent": [dict(r) for r in recent]}


# ── spaced-repetition concepts ───────────────────────────────────────────────

def add_concept(track: str, topic: str, statement: str, due: str) -> bool:
    """Insert a concept unless one with the same statement exists, or the section is
    already full. The per-topic cap (8) is a safety net: extraction is meant to add ~4
    per section, but re-seeding once piled 30 near-duplicate concepts into one section
    (exact-match dedup doesn't catch reworded near-dupes). The cap bounds any section."""
    SECTION_CAP = 8
    from datetime import datetime
    with _conn() as c:
        if c.execute("SELECT 1 FROM concepts WHERE track=? AND statement=?",
                     (track, statement)).fetchone():
            return False
        if c.execute("SELECT COUNT(*) FROM concepts WHERE track=? AND topic=?",
                     (track, topic)).fetchone()[0] >= SECTION_CAP:
            return False
        cap = DECK_CAP.get(track)
        if cap is not None and \
           c.execute("SELECT COUNT(*) FROM concepts WHERE track=?", (track,)).fetchone()[0] >= cap:
            # deck full → retire the single most-mastered card to admit this one;
            # if nothing has graduated yet (top interval is 0), don't add (keep at cap)
            row = c.execute("SELECT id, COALESCE(interval,0) FROM concepts WHERE track=? "
                            "ORDER BY interval DESC, due DESC, id ASC LIMIT 1", (track,)).fetchone()
            if not row or row[1] == 0:
                return False
            c.execute("DELETE FROM active_cards WHERE track=? AND concept_id=?", (track, row[0]))
            c.execute("DELETE FROM concepts WHERE id=?", (row[0],))
        c.execute(
            "INSERT INTO concepts (track, topic, statement, due, created) VALUES (?,?,?,?,?)",
            (track, topic, statement, due, datetime.now().date().isoformat()),
        )
    return True


def due_concepts(track: str, today: str) -> list[dict]:
    with _conn() as c:
        rows = c.execute(
            "SELECT * FROM concepts WHERE track=? AND (due IS NULL OR due<=?) ORDER BY due, id",
            (track, today),
        ).fetchall()
    return [dict(r) for r in rows]


def all_concepts(track: str) -> list[dict]:
    with _conn() as c:
        rows = c.execute("SELECT * FROM concepts WHERE track=? ORDER BY id", (track,)).fetchall()
    return [dict(r) for r in rows]


def concept_tracks() -> list[str]:
    with _conn() as c:
        rows = c.execute("SELECT DISTINCT track FROM concepts").fetchall()
    return [r["track"] for r in rows]


def get_concept(cid: int) -> dict | None:
    with _conn() as c:
        r = c.execute("SELECT * FROM concepts WHERE id=?", (cid,)).fetchone()
    return dict(r) if r else None


def update_concept(cid: int, ease: float, interval: int, reps: int, lapses: int, due: str,
                   reviewed_on: str | None = None) -> None:
    """Write back an SM-2 result. `reviewed_on` stamps the day so the daily session
    cap knows how much of today's batch is already done."""
    with _conn() as c:
        c.execute("UPDATE concepts SET ease=?, interval=?, reps=?, lapses=?, due=?, "
                  "last_review=COALESCE(?, last_review) WHERE id=?",
                  (ease, interval, reps, lapses, due, reviewed_on, cid))


def concept_counts(track: str, today: str) -> dict:
    """Deck counts for today. `due` is the raw backlog; `session_*` is the bounded
    slice actually served — a deck seeded all-at-once must not present as one
    unfinishable pile (see SESSION_CAP in review.py)."""
    with _conn() as c:
        total = c.execute("SELECT COUNT(*) n FROM concepts WHERE track=?", (track,)).fetchone()["n"]
        due = c.execute("SELECT COUNT(*) n FROM concepts WHERE track=? AND (due IS NULL OR due<=?)",
                        (track, today)).fetchone()["n"]
        learned = c.execute("SELECT COUNT(*) n FROM concepts WHERE track=? AND reps>=2",
                            (track,)).fetchone()["n"]
        done_today = c.execute("SELECT COUNT(*) n FROM concepts WHERE track=? AND last_review=?",
                               (track, today)).fetchone()["n"]
        # due and not yet seen today — the real backlog, since a failed card
        # reschedules to interval 0 and would otherwise be counted twice
        pending = c.execute(
            "SELECT COUNT(*) n FROM concepts WHERE track=? AND (due IS NULL OR due<=?) "
            "AND (last_review IS NULL OR last_review<>?)", (track, today, today)).fetchone()["n"]
    return {"total": total, "due": due, "learned": learned,
            "done_today": done_today, "pending": pending}


def set_active_card(track: str, cid: int, question: str, expected: str, angle: str) -> None:
    from datetime import datetime
    with _conn() as c:
        c.execute(
            "INSERT OR REPLACE INTO active_cards (track, concept_id, question, expected, angle, ts) "
            "VALUES (?,?,?,?,?,?)",
            (track, cid, question, expected, angle, datetime.now().isoformat(timespec="seconds")),
        )


def get_active_card(track: str, cid: int) -> dict | None:
    with _conn() as c:
        r = c.execute("SELECT * FROM active_cards WHERE track=? AND concept_id=?",
                      (track, cid)).fetchone()
    return dict(r) if r else None


def clear_active_card(track: str, cid: int) -> None:
    with _conn() as c:
        c.execute("DELETE FROM active_cards WHERE track=? AND concept_id=?", (track, cid))


# ── study-time tracking ──────────────────────────────────────────────────────
STUDY_LOG = Path("~/dashboard-data/data/study-sessions.jsonl")


def log_study(track: str, chapter: int | None, topic: str, minutes: int,
              note: str = "", day: str | None = None) -> None:
    from datetime import datetime
    now = datetime.now()
    d = day or now.date().isoformat()
    rec = {"ts": now.isoformat(timespec="seconds"), "day": d, "track": track,
           "chapter": chapter, "topic": topic, "minutes": int(minutes), "note": note}
    with _conn() as c:
        c.execute("INSERT INTO study_sessions (ts, day, track, chapter, topic, minutes, note) "
                  "VALUES (?,?,?,?,?,?,?)",
                  (rec["ts"], d, track, chapter, topic, rec["minutes"], note))
    try:
        with STUDY_LOG.open("a", encoding="utf-8") as f:
            f.write(json.dumps(rec) + "\n")
    except OSError:
        pass


def study_weekly(track: str | None = None) -> list[dict]:
    """Minutes per ISO-week (keyed by that week's Monday), newest last."""
    q = "SELECT day, minutes, track FROM study_sessions"
    args: tuple = ()
    if track:
        q += " WHERE track=?"; args = (track,)
    from datetime import date as _date, timedelta
    buckets: dict[str, int] = {}
    with _conn() as c:
        for r in c.execute(q, args):
            d = _date.fromisoformat(r["day"])
            monday = (d - timedelta(days=d.weekday())).isoformat()
            buckets[monday] = buckets.get(monday, 0) + r["minutes"]
    return [{"week": k, "minutes": v} for k, v in sorted(buckets.items())]


def study_minutes_by_chapter(track: str) -> dict[int, int]:
    with _conn() as c:
        rows = c.execute("SELECT chapter, SUM(minutes) m FROM study_sessions "
                         "WHERE track=? AND chapter IS NOT NULL GROUP BY chapter", (track,)).fetchall()
    return {r["chapter"]: r["m"] for r in rows}


def study_recent(limit: int = 12) -> list[dict]:
    with _conn() as c:
        rows = c.execute("SELECT * FROM study_sessions ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    return [dict(r) for r in rows]


def study_sessions_range(start_day: str, end_day: str) -> list[dict]:
    with _conn() as c:
        rows = c.execute("SELECT day, track, chapter, topic, minutes FROM study_sessions "
                         "WHERE day >= ? AND day <= ? ORDER BY day, id", (start_day, end_day)).fetchall()
    return [dict(r) for r in rows]


def clock_in(track: str, chapter: int | None = None, topic: str = "") -> None:
    from datetime import datetime
    with _conn() as c:
        c.execute("INSERT OR REPLACE INTO study_clock (id, start_ts, track, chapter, topic) "
                  "VALUES (1, ?, ?, ?, ?)",
                  (datetime.now().isoformat(timespec="seconds"), track, chapter, topic))


def get_clock() -> dict | None:
    with _conn() as c:
        r = c.execute("SELECT * FROM study_clock WHERE id = 1").fetchone()
    return dict(r) if r else None


def clock_clear() -> None:
    with _conn() as c:
        c.execute("DELETE FROM study_clock WHERE id = 1")


def study_total_minutes(track: str | None = None) -> int:
    q = "SELECT COALESCE(SUM(minutes),0) FROM study_sessions"
    args: tuple = ()
    if track:
        q += " WHERE track=?"; args = (track,)
    with _conn() as c:
        return c.execute(q, args).fetchone()[0]


init()
