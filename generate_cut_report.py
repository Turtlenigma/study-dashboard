"""Render the cut-progress infographic (IG-story style) from data/body-comp.json.

Same look as the original "100 DAYS" card, regenerated with the latest data:
weight + 3 composition lines, start/end callouts, a big total-loss number, and
the fat/lean split computed from body-fat % at the endpoints.

    python3 generate_cut_report.py
Outputs PDF + PNG into ~/personal-dashboard/ (filename stamped with end date).
"""
from config import DASHBOARD_DATA
from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
from matplotlib.font_manager import FontProperties

VAULT = Path(DASHBOARD_DATA)
DATA = VAULT / "data/body-comp.json"
OUTDIR = Path(".")

# palette lifted from the original card
BG      = "#F4EFE5"   # warm cream page
PANEL   = "#ECE6D8"   # faint plot fill
NAVY    = "#21344F"   # weight
RUST    = "#C75B2A"   # body fat / accents
OLIVE   = "#5E7A3A"   # muscle
STEEL   = "#5E94B0"   # water
GREY    = "#9A9388"   # captions

plt.rcParams["font.family"] = "DejaVu Sans"
plt.rcParams["axes.edgecolor"] = "#C9C1B0"


def main() -> None:
    d = json.loads(DATA.read_text())
    s, series = d["summary"], d["series"]
    xs = [date.fromisoformat(p["date"]) for p in series]
    w  = [p["weight"]  for p in series]
    bf = [p["bodyfat"] for p in series]
    mu = [p["muscle"]  for p in series]
    wa = [p["water"]   for p in series]

    w0, w1 = s["weight"]["start"], s["weight"]["current"]
    bf0, bf1 = s["bodyfat"]["start"], s["bodyfat"]["current"]
    mu0, mu1 = s["muscle"]["start"], s["muscle"]["current"]
    wa0, wa1 = s["water"]["start"], s["water"]["current"]
    goal = s["goal"]

    days = (xs[-1] - xs[0]).days
    # fat vs lean split of the total loss, from body-fat % at the endpoints
    fat0, fat1 = w0 * bf0 / 100, w1 * bf1 / 100
    fat_lost = fat0 - fat1
    total_lost = w0 - w1
    fat_pct = round(100 * fat_lost / total_lost)
    lean_pct = 100 - fat_pct

    fig = plt.figure(figsize=(6, 10.6), dpi=200)
    fig.patch.set_facecolor(BG)

    # ── headline ────────────────────────────────────────────────
    fig.text(0.5, 0.957, f"{days}  DAYS", ha="center", color=RUST,
             fontsize=30, fontweight="bold")
    fig.text(0.5, 0.933, "every line moved the right way", ha="center",
             color=NAVY, fontsize=13, fontstyle="italic")
    fig.text(0.5, 0.915, f"{xs[0]:%b %d} → {xs[-1]:%b %d, %Y}", ha="center",
             color=GREY, fontsize=10)

    # ── chart ───────────────────────────────────────────────────
    ax = fig.add_axes([0.135, 0.435, 0.73, 0.43])
    ax.set_facecolor(PANEL)
    axr = ax.twinx()

    y_bottom = min(min(w), goal) - 1.5
    ax.fill_between(xs, w, y_bottom, color="#D9D2C2", alpha=0.55, zorder=1)
    ax.plot(xs, w, color=NAVY, lw=2.0, marker="s", ms=2.5, zorder=5)
    axr.plot(xs, wa, color=STEEL, lw=1.6, marker="s", ms=2.2, zorder=4)
    axr.plot(xs, mu, color=OLIVE, lw=1.6, marker="s", ms=2.2, zorder=4)
    axr.plot(xs, bf, color=RUST,  lw=1.6, marker="s", ms=2.2, zorder=4)

    ax.set_ylim(y_bottom, max(w) + 1.5)
    axr.set_ylim(18, 56)
    ax.set_ylabel("Weight (kg)", color=NAVY, fontsize=9)
    axr.set_ylabel("Body composition (%)", color=GREY, fontsize=9)
    ax.tick_params(colors=GREY, labelsize=8)
    axr.tick_params(colors=GREY, labelsize=8)
    for sp in ("top",):
        ax.spines[sp].set_visible(False)
        axr.spines[sp].set_visible(False)
    ax.xaxis.set_major_locator(mdates.MonthLocator())
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%b"))

    # target line
    axr_xmax = xs[-1]
    ax.axhline(goal, color=NAVY, lw=0.9, ls=(0, (4, 3)), alpha=0.45, zorder=2)
    ax.text(xs[0], goal + 0.15, f"target {goal:.0f}", color=NAVY, fontsize=7.5,
            alpha=0.6, va="bottom")

    # endpoint callouts
    ax.annotate(f"{w0:.1f} kg", (xs[0], w0), textcoords="offset points",
                xytext=(6, 8), color=NAVY, fontsize=10, fontweight="bold")
    ax.scatter([xs[0]], [w0], color=NAVY, s=22, zorder=6)
    ax.annotate(f"{w1:.1f} kg", (xs[-1], w1), textcoords="offset points",
                xytext=(-4, 9), ha="right", va="bottom", color=RUST,
                fontsize=10, fontweight="bold")
    ax.scatter([xs[-1]], [w1], color=RUST, s=26, zorder=6)

    def pct_tag(x, y, txt, color, dx=4, dy=0, ha="left"):
        axr.annotate(txt, (x, y), textcoords="offset points", xytext=(dx, dy),
                     ha=ha, color=color, fontsize=8, fontweight="bold")
    pct_tag(xs[0], wa0, f"{wa0:.1f}%", STEEL, dx=2, dy=6)
    pct_tag(xs[-1], wa1, f"{wa1:.1f}%", STEEL, dx=-2, dy=4, ha="right")
    pct_tag(xs[0], mu0, f"{mu0:.1f}%", OLIVE, dx=2, dy=-12)
    pct_tag(xs[-1], mu1, f"{mu1:.1f}%", OLIVE, dx=-2, dy=5, ha="right")
    pct_tag(xs[0], bf0, f"{bf0:.1f}%", RUST, dx=2, dy=6)
    pct_tag(xs[-1], bf1, f"{bf1:.1f}%", RUST, dx=-2, dy=-12, ha="right")

    # ── legend ──────────────────────────────────────────────────
    leg = [("Weight", NAVY, f"{w0:.1f} → {w1:.1f} kg"),
           ("Body fat", RUST, f"{bf0:.1f} → {bf1:.1f} %"),
           ("Muscle", OLIVE, f"{mu0:.1f} → {mu1:.1f} %"),
           ("Water", STEEL, f"{wa0:.1f} → {wa1:.1f} %")]
    cols = [0.17, 0.56]
    rows = [0.345, 0.305]
    for i, (name, color, sub) in enumerate(leg):
        x, y = cols[i % 2], rows[i // 2]
        fig.add_artist(plt.Line2D([x - 0.03], [y + 0.006], marker="s", ms=8,
                                  color=color, linestyle="none"))
        fig.text(x, y, name, color=NAVY, fontsize=11, fontweight="bold", va="center")
        fig.text(x, y - 0.018, sub, color=GREY, fontsize=8, va="center")

    # ── big number ──────────────────────────────────────────────
    fig.text(0.5, 0.165, f"−{abs(total_lost):.1f} kg", ha="center",
             color=NAVY, fontsize=52, fontweight="bold")
    fig.text(0.5, 0.115, f"{fat_pct}% FAT  ·  {lean_pct}% LEAN", ha="center",
             color=RUST, fontsize=13, fontweight="bold")
    to_go = w1 - goal
    fig.text(0.5, 0.085, f"{to_go:.1f} kg to the {goal:.0f} kg target",
             ha="center", color=GREY, fontsize=10)

    fig.text(0.5, 0.035, f"BABA  ·  THE CUT  ·  DAY {days}", ha="center",
             color=GREY, fontsize=9, fontweight="bold")

    stamp = xs[-1].isoformat()
    pdf = OUTDIR / f"cut-report-{stamp}.pdf"
    png = OUTDIR / f"cut-report-{stamp}.png"
    fig.savefig(pdf, facecolor=BG)
    fig.savefig(png, facecolor=BG)
    print(f"wrote {pdf}")
    print(f"wrote {png}")
    print(f"{days} days · {total_lost:+.1f} kg · {fat_pct}% fat / {lean_pct}% lean · "
          f"{to_go:.1f} to target")


if __name__ == "__main__":
    main()
