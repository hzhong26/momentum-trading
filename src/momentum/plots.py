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
    vline: tuple | None = None,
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
    if vline is not None:  # (x, label): e.g. where the final test starts
        ax.axvline(vline[0], color=INK_2, linewidth=1, zorder=1)
        ax.annotate(vline[1], (vline[0], 1), xycoords=("data", "axes fraction"), xytext=(6, -4),
                    textcoords="offset points", va="top", fontsize=8.5, color=INK_2)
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


def exposure_with_drawdown(exposure: pd.Series, drawdown: pd.Series, name: str, title: str, subtitle: str,
                           note: tuple, color: str, dd_color: str, dd_title: str) -> Path:
    """A strategy's net exposure (%, top) over the market's drawdown (fraction, bottom), same dates."""
    fig, (ax, ax2) = plt.subplots(2, 1, figsize=(9, 6.2), dpi=DPI, sharex=True,
                                  gridspec_kw={"height_ratios": [2.6, 1], "hspace": 0.28})
    fig.patch.set_facecolor(SURFACE)
    for a in (ax, ax2):
        _style(a)
    e = exposure.dropna()
    ax.plot(e.index, e.values, color=color, linewidth=2, solid_capstyle="round", solid_joinstyle="round")
    ax.fill_between(e.index, e.values, 0, color=color, alpha=0.10, linewidth=0)
    ax.axhline(0, color=AXIS, linewidth=1, zorder=1)
    ax.scatter([e.index[-1]], [e.iloc[-1]], s=36, color=color, edgecolors=SURFACE, linewidths=2, zorder=3)
    ax.yaxis.set_major_formatter(mticker.StrMethodFormatter("{x:+.0f}%"))
    ax.margins(x=0.01)
    x, y, text, dx, dy = note
    ax.annotate(text, (x, y), xytext=(dx, dy), textcoords="offset points", va="center",
                ha="right" if dx < 0 else "left", fontsize=8.5, color=INK_2, arrowprops=dict(arrowstyle="-", color=AXIS, lw=0.8))
    _titles(ax, title, subtitle)
    _end_labels(fig, ax, [(e.index[-1], e.iloc[-1], f"{e.iloc[-1]:+.0f}%")])
    d = drawdown.dropna()
    ax2.plot(d.index, d.values, color=dd_color, linewidth=1.6, solid_capstyle="round", solid_joinstyle="round")
    ax2.fill_between(d.index, d.values, 0, color=dd_color, alpha=0.10, linewidth=0)
    ax2.yaxis.set_major_formatter(mticker.StrMethodFormatter("{x:.0%}"))
    ax2.text(0, 1.04, dd_title, transform=ax2.transAxes, fontsize=9, color=INK_2, va="bottom")
    ax.tick_params(labelbottom=False)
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


# Diverging pair from the reference palette: red (negative) <-> grey midpoint <-> blue (positive)
NEG, MID, POS = "#ec4647", "#efefef", "#257de0"


def histogram(values, real: float, name: str, title: str, subtitle: str | None = None,
              color: str = SERIES[0], real_label: str = "Real", bins: int = 30) -> Path:
    """Distribution of random results in quiet grey, with the real result as one coloured line."""
    fig, ax = _figure(height=4.0)
    ax.hist(values, bins=bins, color=AXIS, edgecolor=SURFACE, linewidth=1, zorder=2)
    ax.axvline(real, color=color, linewidth=2.5, zorder=3)
    top = ax.get_ylim()[1]
    ax.annotate(real_label, (real, top * 0.92), xytext=(8, 0), textcoords="offset points", fontsize=9, color=INK,
                va="center", ha="left" if real <= np.median(values) + 2 * np.std(values) else "right")
    ax.set_ylabel("Random runs", fontsize=9)
    _titles(ax, title, subtitle)
    return _save(fig, name)


def heatmap(df: pd.DataFrame, name: str, title: str, subtitle: str | None = None, fmt: str = "{:+.0%}",
            highlight: tuple[int, int] | None = None, lim: float | None = None, width: float = 9) -> Path:
    """Rows x columns of signed values on the diverging scale, each cell labelled.

    highlight: (row, col) of one cell to outline, e.g. the textbook setting.
    lim: colour-scale limit (default: the largest absolute value), so several heatmaps can share one scale.
    """
    from matplotlib.colors import LinearSegmentedColormap

    cmap = LinearSegmentedColormap.from_list("div", [NEG, MID, POS])
    lim = lim or float(np.nanmax(np.abs(df.to_numpy()))) or 1.0
    fig, ax = plt.subplots(figsize=(width, 0.38 * len(df) + 1.6), dpi=DPI)
    fig.patch.set_facecolor(SURFACE)
    ax.imshow(df.to_numpy(), cmap=cmap, vmin=-lim, vmax=lim, aspect="auto")
    ax.set_xticks(range(df.shape[1]), [str(c) for c in df.columns])
    ax.set_yticks(range(df.shape[0]), list(df.index))
    ax.tick_params(colors=INK_2, labelsize=9, length=0)
    for side in ax.spines.values():
        side.set_visible(False)
    ax.set_xticks(np.arange(-0.5, df.shape[1]), minor=True)
    ax.set_yticks(np.arange(-0.5, df.shape[0]), minor=True)
    ax.grid(which="minor", color=SURFACE, linewidth=2)
    ax.tick_params(which="minor", length=0)
    for (r, c), v in np.ndenumerate(df.to_numpy()):
        if not np.isnan(v):
            label = fmt.format(0.0 if abs(v) < 0.005 else v).replace("+0%", "0%").replace("-", "−")
            ax.text(c, r, label, ha="center", va="center", fontsize=7.5,
                    color="#ffffff" if abs(v) > 0.6 * lim else INK)
    if highlight is not None:
        from matplotlib.patches import Rectangle

        r, c = highlight
        ax.add_patch(Rectangle((c - 0.5, r - 0.5), 1, 1, fill=False, edgecolor=INK, linewidth=2.2, zorder=4))
    _titles(ax, title, subtitle)
    return _save(fig, name)


def hbar(values: pd.Series, name: str, title: str, subtitle: str | None = None, fmt: str = "{:+.1%}") -> Path:
    """Horizontal bars sorted by value; positive blue, negative red, value at each bar's end."""
    v = values.sort_values()
    fig, ax = _figure(height=0.32 * len(v) + 1.4)
    ax.grid(False)
    ax.grid(True, axis="x", color=GRID, linewidth=1)
    colors = [POS if x >= 0 else NEG for x in v]
    ax.barh(range(len(v)), v.to_numpy(), color=colors, height=0.6, zorder=2)
    ax.set_yticks(range(len(v)), list(v.index))
    ax.axvline(0, color=AXIS, linewidth=1, zorder=1)
    span = float(v.abs().max()) or 1.0
    for i, x in enumerate(v):
        ax.annotate(fmt.format(x), (x, i), xytext=(4 if x >= 0 else -4, 0), textcoords="offset points",
                    ha="left" if x >= 0 else "right", va="center", fontsize=8.5, color=INK)
    ax.set_xlim(min(0, v.min()) - 0.25 * span, max(0, v.max()) + 0.25 * span)
    digits = 1 if span < 0.03 else 0
    ax.xaxis.set_major_formatter(mticker.FuncFormatter(lambda x, _: f"{x:+.{digits}%}" if abs(x) > 1e-12 else "0%"))
    _titles(ax, title, subtitle)
    return _save(fig, name)


def heatmap_pair(left: pd.DataFrame, right: pd.DataFrame, left_title: str, right_title: str, name: str,
                 title: str, subtitle: str | None = None, fmt: str = "{:+.2f}",
                 highlight: tuple[int, int] | None = None) -> Path:
    """Two heatmaps side by side on one diverging scale (same rows and columns), labelled cells."""
    from matplotlib.colors import LinearSegmentedColormap
    from matplotlib.patches import Rectangle

    cmap = LinearSegmentedColormap.from_list("div", [NEG, MID, POS])
    lim = float(np.nanmax(np.abs(np.concatenate([left.to_numpy().ravel(), right.to_numpy().ravel()])))) or 1.0
    fig, axes = plt.subplots(1, 2, figsize=(9.5, 0.5 * len(left) + 2.0), dpi=DPI, sharey=True)
    fig.patch.set_facecolor(SURFACE)
    for k, (ax, df, sub) in enumerate(zip(axes, (left, right), (left_title, right_title))):
        ax.imshow(df.to_numpy(), cmap=cmap, vmin=-lim, vmax=lim, aspect="auto")
        ax.set_xticks(range(df.shape[1]), [str(c) for c in df.columns])
        ax.set_yticks(range(df.shape[0]), list(df.index))
        ax.tick_params(colors=INK_2, labelsize=9, length=0)
        for side in ax.spines.values():
            side.set_visible(False)
        ax.set_xticks(np.arange(-0.5, df.shape[1]), minor=True)
        ax.set_yticks(np.arange(-0.5, df.shape[0]), minor=True)
        ax.grid(which="minor", color=SURFACE, linewidth=2)
        ax.tick_params(which="minor", length=0)
        for (r, c), v in np.ndenumerate(df.to_numpy()):
            ax.text(c, r, fmt.format(v).replace("-", "−"), ha="center", va="center", fontsize=9,
                    color="#ffffff" if abs(v) > 0.6 * lim else INK)
        if highlight is not None:
            ax.add_patch(Rectangle((highlight[1] - 0.5, highlight[0] - 0.5), 1, 1, fill=False, edgecolor=INK,
                                   linewidth=2.6, zorder=5))
        ax.set_title(sub, loc="left", fontsize=10, color=INK_2, pad=6)
    fig.tight_layout(rect=(0, 0, 1, 0.84))
    fig.text(0.01, 0.97, title, ha="left", va="top", fontsize=12, fontweight="bold", color=INK)
    if subtitle:
        fig.text(0.01, 0.905, subtitle, ha="left", va="top", fontsize=9, color=INK_2)
    return _save(fig, name)
