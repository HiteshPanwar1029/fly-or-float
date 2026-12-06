import json

import matplotlib

matplotlib.use("Agg")
import matplotlib.dates
import matplotlib.pyplot as plt
import pandas as pd
from matplotlib.ticker import FuncFormatter, PercentFormatter

from . import ROOT
from .db import connect

BLUE, ORANGE, INK, MUTED, GRID = "#257de0", "#f47230", "#191919", "#666666", "#e6e6e6"
OUT = ROOT / "reports" / "figures"
SOURCE = "Source: US Census Bureau, U.S. Imports of Merchandise, Jan 2022 to Sep 2026"

plt.rcParams.update({
    "font.family": "DejaVu Sans", "font.size": 10, "text.color": INK, "axes.labelcolor": MUTED,
    "xtick.color": MUTED, "ytick.color": MUTED, "axes.spines.top": False, "axes.spines.right": False,
    "axes.spines.left": False, "axes.edgecolor": GRID, "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.8,
    "axes.axisbelow": True, "xtick.major.size": 0, "ytick.major.size": 0, "savefig.dpi": 160,
})


def finish(fig, title: str, sub: str, name: str, top: float) -> None:
    fig.text(0.02, 0.97, title, fontsize=13.5, fontweight="bold", va="top")
    fig.text(0.02, 0.90, sub, fontsize=10, color=MUTED, va="top")
    fig.text(0.02, 0.015, SOURCE, fontsize=8, color=MUTED)
    fig.tight_layout(rect=(0.01, 0.05, 0.99, top))
    fig.savefig(OUT / name, facecolor="white")
    plt.close(fig)


def break_even(rows: list[dict]) -> None:
    rows = rows[::-1]
    fig, ax = plt.subplots(figsize=(8.6, 4.5))
    for i, r in enumerate(rows):
        ax.plot([r["p_low"], r["p_high"]], [i, i], color=BLUE, alpha=0.3, lw=7, solid_capstyle="round")
        ax.plot(r["p_lost_sale"], i, "o", color=BLUE, ms=9, mec="white", mew=1.5)
        ax.text(r["p_high"] + 0.013, i, f"{r['p_lost_sale']:.0%}", va="center", color=INK)
    ax.set_yticks(range(len(rows)), [r["product"] for r in rows], color=INK)
    ax.grid(axis="y", visible=False)
    ax.set_xlim(0, 0.5)
    ax.xaxis.set_major_formatter(PercentFormatter(1, 0))
    ax.set_xlabel("Chance of losing the sale if it goes by sea")
    finish(fig, "A mouse is worth flying at a 9% risk of a lost sale. A keyboard needs 30%.",
           "Break-even risk by product. Goods from Vietnam, air at $7.08/kg. Bars show 95% bootstrap ranges.", "break_even.png", 0.86)


def keyboards(df: pd.DataFrame) -> None:
    fig, axes = plt.subplots(1, 2, figsize=(8.6, 3.9))
    for ax, col, label in ((axes[0], "tonnes", "Tonnes per month"), (axes[1], "value_per_kg", "Declared value per kg")):
        ax.plot(df.month, df[col], color=BLUE, lw=2)
        ax.plot(df.month.iloc[-1], df[col].iloc[-1], "o", color=BLUE, ms=8, mec="white", mew=1.5)
        ax.set_title(label, loc="left", fontsize=10, color=INK)
        ax.set_ylim(0)
        ax.grid(axis="x", visible=False)
        ax.xaxis.set_major_locator(matplotlib.dates.YearLocator())
        ax.xaxis.set_major_formatter(matplotlib.dates.DateFormatter("%Y"))
    axes[0].yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v / 1000:.0f}K" if v else "0"))
    axes[1].yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"${v:.0f}"))
    finish(fig, "Chinese \"keyboards\": far more weight, worth far less per kilo",
           "US imports from China declared under tariff code 8471.60.2000", "keyboards.png", 0.85)


def tariff_pause(df: pd.DataFrame) -> None:
    fig, axes = plt.subplots(1, 3, figsize=(8.6, 3.7), sharey=True)
    for ax, (p, tag, c) in zip(axes, (("Headsets", "exposed to the tariff", ORANGE), ("Webcams", "exposed to the tariff", ORANGE), ("Mice", "exempt", BLUE))):
        s = df[(df["product"] == p) & (df.month < "2026-01-01")]
        ax.axvspan(pd.Timestamp("2025-04-01"), pd.Timestamp("2025-07-31"), color="#f2f2f2", lw=0)
        ax.axhline(0, color=MUTED, lw=1)
        ax.plot(s.month, s.unusual_pp * 100, color=c, lw=2)
        ax.set_title(f"{p} ({tag})", loc="left", fontsize=10, color=INK)
        ax.grid(axis="x", visible=False)
        ax.xaxis.set_major_locator(matplotlib.dates.YearLocator())
        ax.xaxis.set_major_formatter(matplotlib.dates.DateFormatter("%Y"))
    axes[0].set_ylabel("Points above or below usual")
    finish(fig, "Headsets flew in during the 2025 tariff pause. Exempt mice did not.",
           "Share of weight flown, against the same month in the two years before. Shaded: the pause, April to July 2025.", "tariff_pause.png", 0.84)


def main() -> None:
    con = connect()
    res = json.loads((ROOT / "reports" / "results.json").read_text())
    break_even(res["break_even"])
    keyboards(con.execute("SELECT * FROM china_keyboards ORDER BY month").df())
    tariff_pause(con.execute("SELECT * FROM monthly_air_share WHERE unusual_pp IS NOT NULL ORDER BY month").df())


if __name__ == "__main__":
    main()
