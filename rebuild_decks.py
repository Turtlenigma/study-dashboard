#!/usr/bin/env python3
"""Nightly: pre-render fresh review cards for every concept deck (new wording each
night). Runs ~03:30, after the vault's 03:00 auto-triage, so the local LLM isn't
doing both at once. Manual trigger: `python3 ~/personal-dashboard/rebuild_decks.py`."""
import sys
sys.path.insert(0, ".")

import db
import review
import tracks

if __name__ == "__main__":
    for tid in db.concept_tracks():
        t = tracks.load_track(tid)
        if t:
            n = review.build_deck(t)
            print(f"{tid}: rebuilt {n} cards")
