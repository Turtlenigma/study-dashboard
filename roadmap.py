"""Roadmaps — the enumerable material behind each domain, and what's open now.

Six roadmaps were researched independently and their files agree on a core
(id/name/can/source/band/requires) while carrying domain-specific extras —
`graded` for software, `equipment` for electronics, `verify` for mandarin,
`calendar_gated` for building. This module normalises the core and passes the
extras through rather than flattening them away.

Two display rules inherited from the design review, and they are load-bearing:

  * **Never show the complement.** "6 of 48 done" is geography; "42 remaining" is
    an invoice. The debt lives in the subtraction. The one place this system
    already made that mistake — a flat "22 due" on the SRS deck — went unopened
    for six weeks.

  * **Nothing is locked.** A node whose prerequisites aren't met is `ahead`, not
    blocked. It reads as territory further out, not as a door that won't open.
"""
from config import DASHBOARD_DATA
from __future__ import annotations

import json
from pathlib import Path

VAULT = Path(DASHBOARD_DATA)
SKILLS = VAULT / "data/skills"

# order matters: it is the order they appear on the emblem
ORDER = ["math", "software", "electronics", "mandarin", "physical", "building"]
BAND_ORDER = "EDCBAS"        # shallow -> deep


def _load(domain: str) -> dict | None:
    p = SKILLS / f"{domain}-roadmap.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def load(domain: str) -> dict | None:
    """Normalised roadmap: regions of nodes, each with a computed state."""
    raw = _load(domain)
    if not raw:
        return None

    done = set(raw.get("already_done") or [])
    nodes = [n for r in raw.get("regions", []) for n in r.get("nodes", [])]
    for n in nodes:                      # some files mark it on the node instead
        if n.get("status") == "done" or n.get("done"):
            done.add(n["id"])

    # Material a roadmap deliberately did NOT rebuild because it is already tracked
    # elsewhere — math's precalc chapters, electronics' Arduino kit. Without this the
    # map reads as zero progress in a domain where real work is done.
    up = raw.get("upstream") or {}
    up_region = None
    if up.get("file"):
        f = VAULT / up["file"]
        if f.exists():
            topics = list(json.loads(f.read_text(encoding="utf-8"))["topics"].items())
            if up.get("limit"):
                topics = topics[: up["limit"]]
            up_region = {
                "id": "upstream", "name": up.get("region_name", "Already tracked"),
                "band": up.get("band"), "upstream": True,
                "cells": [{"id": f"upstream/{i}", "name": k, "can": "", "source": up.get("what", ""),
                           "band": up.get("band"), "unmet": [], "extras": {},
                           "state": "done" if t.get("done") else "open" if i == 0 or topics[i - 1][1].get("done") else "ahead"}
                          for i, (k, t) in enumerate(topics)],
            }

    known = {n["id"] for n in nodes}
    regions = []
    for r in raw.get("regions", []):
        cells = []
        for n in r.get("nodes", []):
            # only gate on prerequisites inside this domain; a cross-domain
            # `draws_on` is a bill to another roadmap, not a lock on this one
            unmet = [q for q in (n.get("requires") or []) if q in known and q not in done]
            # some files also gate on material outside the roadmap (math names the
            # precalc chapters a node still needs); that gates too
            unmet += list(n.get("unmet_prereq") or [])
            state = ("done" if n["id"] in done
                     else "open" if not unmet
                     else "ahead")
            cells.append({
                "id": n["id"], "name": n.get("name", n["id"]),
                "can": n.get("can", ""), "source": n.get("source", ""),
                "band": n.get("band"), "state": state, "unmet": unmet,
                "extras": {k: v for k, v in n.items()
                           if k in ("graded", "equipment", "verify", "feeds",
                                    "draws_on", "calendar_gated", "evidence",
                                    "hours", "capacity", "track", "why", "note")},
            })
        regions.append({"id": r.get("id", ""), "name": r.get("name", ""),
                        "band": r.get("band"), "cells": cells})
    if up_region:
        regions.insert(0, up_region)          # it comes first: it is the earlier material

    nodes = nodes + (up_region["cells"] if up_region else [])
    counts = {"done": 0, "open": 0, "ahead": 0}
    for r in regions:
        for c in r["cells"]:
            counts[c["state"]] += 1
    return {
        "domain": domain, "regions": regions, "counts": counts,
        "total": len(nodes),
        "note": raw.get("source_note") or raw.get("note") or "",
        "gaps": raw.get("gaps") or [],
        "findings": raw.get("key_findings") or [],
    }


def all_domains() -> list[dict]:
    out = []
    for d in ORDER:
        r = load(d)
        if r:
            out.append(r)
    return out


def frontier(limit: int | None = None) -> list[dict]:
    """Every node open right now, across all six. This is the actionable set —
    and the useful ones are rarely where the curriculum order would put them."""
    out = []
    for r in all_domains():
        for reg in r["regions"]:
            for c in reg["cells"]:
                if c["state"] == "open":
                    out.append({**c, "domain": r["domain"], "region": reg["name"]})
    # a C-band node with no prerequisites is more interesting than an E-band one,
    # so surface depth first rather than burying it under the obvious next steps
    out.sort(key=lambda c: "EDCBA".index(c["band"][0]) if c.get("band") else 0,
             reverse=True)
    return out[:limit] if limit else out


def next_for(domain: str, deepest: bool = False) -> dict | None:
    """The open node a domain row should point at.

    SHALLOWEST band first by default — the row answers "what do I do next",
    and the deepest unblocked node is a different question. Sorting by depth put
    'Version control for one person' in front of a man halfway through week 2 of
    C++, and 'Limits & continuity' in front of precalc chapter 6. The deepest-first
    view still exists, deliberately, on /roadmap's frontier; pass deepest=True."""
    r = load(domain)
    if not r:
        return None
    open_nodes = [c for reg in r["regions"] for c in reg["cells"]
                  if c["state"] == "open" and not reg.get("upstream")]
    if not open_nodes:
        return None
    open_nodes.sort(key=lambda c: BAND_ORDER.index(c["band"][0]) if c.get("band") else 0,
                    reverse=deepest)
    return open_nodes[0]
