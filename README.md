# study-dashboard 📚

A self-hosted dashboard for **learning something hard on your own** — an
exam you're preparing for, a curriculum you've built yourself, a skill
you're determined to earn. It tracks what you actually know (not what
you've merely read), drills you where you're weak, and shows your whole
effort — study time, skills, health, even money — on one calm page.

Extracted from a live personal system that carried a self-taught,
multi-subject exam preparation. The engine is generic: point it at your
own subjects and it does the same work for you.

## What it does

- **Tracks with honest gauges** — chapters you've ticked vs. chapters
  you've *demonstrated* (an evidence gate: enough attempts, high enough
  accuracy — a tick you can't back up stays hollow).
- **Generates practice** — a local LLM writes drill problems and grades
  your answers; wrong answers feed a mistake analysis that routes you to
  exactly the sections that need you.
- **Spaced repetition** — concepts become cards; a nightly rebuild keeps
  the deck matched to where you actually are.
- **Timed mock exams** — with per-chapter review flows for the aftermath.
- **Clock-in study timer** — every domain gets its own colour; your week
  is a stacked bar you can read at a glance.
- **The skills hexagon** — six life domains on one emblem, each spoke
  growing as you climb its ladder.
- **Life alongside learning** — optional body-composition and finance
  cards, because the person doing the studying is also a person.

## Design

The visual system was rebuilt by committee — a design board of four
personas arguing it out (the full method deserves its own writeup).
The result: an OKLCH-authored palette on one hue spine, a strict 4px
vertical module with integer leadings, one hero number per screen, and
**two genuinely different compositions** for desk and phone — a wide
screen and a phone are different mediums, not different widths.

## Running it

```bash
pip install fastapi uvicorn jinja2
export DASHBOARD_DATA=~/my-study-data   # your data directory (see config.py)
uvicorn app:app --port 8090
```

A local LLM (llama.cpp server / Ollama, OpenAI-compatible route) powers
problem generation, grading, and the focus note; without one, tracking,
timers and charts run fine — generation features wait politely.

Data formats are plain JSON (tracks, progress, skills) and SQLite (study
sessions, attempts, spaced repetition). Nothing leaves your machine.
