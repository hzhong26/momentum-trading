"""Charts for the README, saved as PNGs under results/figures/.

One consistent look: thin 2px lines, hairline grey grid, text in ink colours (never the
series colour), a legend whenever there are two or more series, and a direct label at each
line's end. End labels that would overlap are spread apart and joined to their line by a
thin leader. Every chart has a matching table in results/tables/.
"""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import matplotlib.ticker as mticker  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from momentum.config import PROJECT_ROOT  # noqa: E402

FIG_DIR = PROJECT_ROOT / "results" / "figures"

# Validated categorical order (dataviz reference palette, light mode). Assign in this order,
# never cycled. Each chart passes `colors` explicitly so an entity keeps its colour across charts.
SERIES = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"]
SURFACE = "#ffffff"
INK = "#191919"
INK_2 = "#666666"
GRID = "#e7e7e7"
AXIS = "#c2c2c2"
DPI = 150
LABEL_GAP_PX = 20  # minimum vertical gap between end labels

# One colour per entity, used in every chart.
COLORS = {
    "A": SERIES[0],     # Strategy A
    "B": SERIES[1],     # Strategy B
    "SPY": SERIES[2],   # market
    "LONG": SERIES[3],  # long-only momentum
    "UMD": SERIES[6],   # Ken French momentum factor
}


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
    fig, ax = plt.subplots(figsize=(width, height), dpi=DPI)
    fig.patch.set_facecolor(SURFACE)
    _style(ax)
    return fig, ax


def _titles(ax: plt.Axes, title: str, subtitle: str | None) -> None:
    ax.set_title(title, loc="left", fontsize=12, color=INK, pad=24 if subtitle else 10, fontweight="bold")
    if subtitle:
        ax.text(0, 1.02, subtitle, transform=ax.transAxes, fontsize=9, color=INK_2, va="bottom")


def _save(fig: plt.Figure, name: str) -> Path:
    FIG_DIR.mkdir(parents=True, exist_ok=True)
    path = FIG_DIR / f"{name}.png"
    fig.savefig(path, bbox_inches="tight", facecolor=SURFACE)
    plt.close(fig)
    return path


def _spread(ys: list[float], gap: float) -> list[float]:
    """Move label positions (pixels) apart so neighbours are at least `gap` apart."""
    order = np.argsort(ys)
    out = np.array(ys, dtype=float)
    for k in range(1, len(order)):
        prev, cur = order[k - 1], order[k]
        if out[cur] - out[prev] < gap:
            out[cur] = out[prev] + gap
    shift = (np.mean(ys) - np.mean(out))  # recentre the block on the original positions
    return list(out + shift) if len(ys) > 1 and (out != np.array(ys)).any() else list(out)


def _end_labels(fig, ax, ends: list[tuple]) -> None:
    """ends: (x, y, text). Labels sit right of each line's end; overlaps get leader lines."""
    fig.canvas.draw()
    to_px = ax.transData.transform
    px = [to_px((float(ax.xaxis.convert_units(x)), float(y)))[1] for x, y, _ in ends]
    spread = _spread(px, LABEL_GAP_PX)
    for (x, y, text), p0, p1 in zip(ends, px, spread):
        dy_points = (p1 - p0) * 72 / DPI
        moved = abs(dy_points) > 1
        ax.annotate(text, (x, y), xytext=(10, dy_points), textcoords="offset points", va="center", fontsize=9,
                    color=INK, arrowprops=dict(arrowstyle="-", color=AXIS, lw=0.8, shrinkA=0, shrinkB=3) if moved else None)


def line_chart(
    series: dict[str, pd.Series],
    name: str,
    title: str,
    subtitle: str | None = None,
    colors: list[str] | None = None,
    ylabel: str | None = None,
    log: bool = False,
    yfmt: str = "{x:,.1f}",
    end_fmt: str = "{:,.2f}",
    ylim: tuple[float, float] | None = None,
    area: bool = False,
    end_labels: bool = True,
    zero_line: bool = False,
    notes: list[tuple] | None = None,
    legend_loc: str = "upper left",
) -> Path:
    """Lines in fixed colours, a legend (2+ series) and a label at each line's end.

    notes: optional (x, y, text) or (x, y, text, dx, dy) callouts, e.g. to mark an event;
    dx/dy is the label offset in points (default: centred below the point).
    """
    fig, ax = _figure()
    colors = colors or SERIES
    ends = []
    for i, (label, s) in enumerate(series.items()):
        s = s.dropna()
        c = colors[i]
        ax.plot(s.index, s.values, color=c, linewidth=2 if len(series) <= 3 else 1.6,
                solid_capstyle="round", solid_joinstyle="round", label=label)
        if area and len(series) == 1:
            ax.fill_between(s.index, s.values, 0 if not ylim else max(ylim[0], 0), color=c, alpha=0.10, linewidth=0)
        if end_labels:
            ax.scatter([s.index[-1]], [s.iloc[-1]], s=36, color=c, edgecolors=SURFACE, linewidths=2, zorder=3)
            ends.append((s.index[-1], s.iloc[-1], end_fmt.format(s.iloc[-1])))
    if zero_line:
        ax.axhline(0, color=AXIS, linewidth=1, zorder=1)
    if log:
        ax.set_yscale("log")
        ax.yaxis.set_major_locator(mticker.LogLocator(base=10, subs=(1.0, 2.0, 5.0)))
        ax.yaxis.set_minor_locator(mticker.NullLocator())
    ax.yaxis.set_major_formatter(mticker.StrMethodFormatter(yfmt))
    if ylim:
        ax.set_ylim(*ylim)
    if ylabel:
        ax.set_ylabel(ylabel, fontsize=9)
    ax.margins(x=0.01)
    for note in notes or []:
        x, y, text = note[:3]
        dx, dy = note[3:5] if len(note) == 5 else (0, -18)
        ax.annotate(text, (x, y), xytext=(dx, dy), textcoords="offset points", va="center",
                    ha="right" if dx < 0 else "left" if dx > 0 else "center", fontsize=8.5, color=INK_2,
                    arrowprops=dict(arrowstyle="-", color=AXIS, lw=0.8))
    _titles(ax, title, subtitle)
    if len(series) > 1:
        leg = ax.legend(loc=legend_loc, frameon=False, fontsize=9, labelcolor=INK)
        for line in leg.get_lines():
            line.set_linewidth(2)
    if ends:
        _end_labels(fig, ax, ends)
    return _save(fig, name)


def bar_chart(
    groups: dict[str, list[float]],
    categories: list[str],
    name: str,
    title: str,
    subtitle: str | None = None,
    colors: list[str] | None = None,
    yfmt: str = "{x:.1%}",
    value_fmt: str = "{:.2%}",
) -> Path:
    """Grouped columns: one colour per group, thin bars with a surface gap, value at each cap."""
    fig, ax = _figure(height=4.2)
    colors = colors or SERIES
    n = len(groups)
    x = np.arange(len(categories))
    width = min(0.32, 0.8 / n)
    for i, (label, vals) in enumerate(groups.items()):
        pos = x + (i - (n - 1) / 2) * width
        bars = ax.bar(pos, vals, width=width * 0.9, color=colors[i], label=label, zorder=2)
        for b, v in zip(bars, vals):
            ax.annotate(value_fmt.format(v), (b.get_x() + b.get_width() / 2, v), xytext=(0, 3 if v >= 0 else -11),
                        textcoords="offset points", ha="center", fontsize=8, color=INK)
    ax.axhline(0, color=AXIS, linewidth=1, zorder=1)
    ax.set_xticks(x, categories)
    ax.yaxis.set_major_formatter(mticker.StrMethodFormatter(yfmt))
    _titles(ax, title, subtitle)
    if n > 1:
        ax.legend(loc="upper left", frameon=False, fontsize=9, labelcolor=INK, ncols=n)
    ax.margins(y=0.15)
    return _save(fig, name)
