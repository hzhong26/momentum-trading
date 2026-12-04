"""Charts for the README, saved as PNGs under results/figures/.

One consistent look: thin 2px lines, hairline grey grid, text in ink colours (never the
series colour), a legend whenever there are two or more series, plus a direct label at
each line's end. Every chart has a matching table in results/tables/.
"""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import matplotlib.ticker as mticker  # noqa: E402
import pandas as pd  # noqa: E402

from momentum.config import PROJECT_ROOT  # noqa: E402

FIG_DIR = PROJECT_ROOT / "results" / "figures"

# Validated categorical order (dataviz reference palette, light mode). Assign in this order,
# never cycled. The first three pass the all-pairs colour-blind checks.
SERIES = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"]
SURFACE = "#ffffff"
INK = "#191919"
INK_2 = "#666666"
GRID = "#e7e7e7"
AXIS = "#c2c2c2"


def _style(ax: plt.Axes) -> None:
    ax.set_facecolor(SURFACE)
    ax.grid(True, axis="y", color=GRID, linewidth=1, linestyle="-")
    ax.set_axisbelow(True)
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color(AXIS)
    ax.tick_params(colors=INK_2, labelsize=9, length=0)
    ax.xaxis.label.set_color(INK_2)
    ax.yaxis.label.set_color(INK_2)


def _figure(width: float = 9, height: float = 4.6) -> tuple[plt.Figure, plt.Axes]:
    fig, ax = plt.subplots(figsize=(width, height), dpi=150)
    fig.patch.set_facecolor(SURFACE)
    _style(ax)
    return fig, ax


def _titles(fig: plt.Figure, ax: plt.Axes, title: str, subtitle: str | None) -> None:
    ax.set_title(title, loc="left", fontsize=12, color=INK, pad=24 if subtitle else 10, fontweight="semibold")
    if subtitle:
        ax.text(0, 1.02, subtitle, transform=ax.transAxes, fontsize=9, color=INK_2, va="bottom")


def _save(fig: plt.Figure, name: str) -> Path:
    FIG_DIR.mkdir(parents=True, exist_ok=True)
    path = FIG_DIR / f"{name}.png"
    fig.savefig(path, bbox_inches="tight", facecolor=SURFACE)
    plt.close(fig)
    return path


def line_chart(
    series: dict[str, pd.Series],
    name: str,
    title: str,
    subtitle: str | None = None,
    ylabel: str | None = None,
    log: bool = False,
    yfmt: str = "{x:,.1f}",
    end_fmt: str = "{:,.2f}",
    ylim: tuple[float, float] | None = None,
    area: bool = False,
) -> Path:
    """Lines in fixed colour order, with a legend (2+ series) and an end label on each line."""
    fig, ax = _figure()
    ends = []
    for i, (label, s) in enumerate(series.items()):
        s = s.dropna()
        color = SERIES[i]
        ax.plot(s.index, s.values, color=color, linewidth=2, solid_capstyle="round", solid_joinstyle="round", label=label)
        if area and len(series) == 1:
            ax.fill_between(s.index, s.values, ylim[0] if ylim else 0, color=color, alpha=0.10, linewidth=0)
        ax.scatter([s.index[-1]], [s.iloc[-1]], s=36, color=color, edgecolors=SURFACE, linewidths=2, zorder=3)
        ends.append((s.index[-1], s.iloc[-1], end_fmt.format(s.iloc[-1])))
    for x, y, text in ends:
        ax.annotate(text, (x, y), xytext=(8, 0), textcoords="offset points", va="center", fontsize=9, color=INK)
    if log:
        ax.set_yscale("log")
        ax.yaxis.set_major_locator(mticker.LogLocator(base=10, subs=(1.0, 2.0, 5.0)))
        ax.yaxis.set_major_formatter(mticker.StrMethodFormatter(yfmt))
        ax.yaxis.set_minor_locator(mticker.NullLocator())
    else:
        ax.yaxis.set_major_formatter(mticker.StrMethodFormatter(yfmt))
    if ylim:
        ax.set_ylim(*ylim)
    if ylabel:
        ax.set_ylabel(ylabel, fontsize=9)
    ax.margins(x=0.01)
    _titles(fig, ax, title, subtitle)
    if len(series) > 1:
        leg = ax.legend(loc="upper left", frameon=False, fontsize=9, labelcolor=INK)
        for line in leg.get_lines():
            line.set_linewidth(2)
    return _save(fig, name)
