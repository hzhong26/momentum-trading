"""Trading rules: turn signals into orders.

A strategy's `decide(view, weights)` sees only F_t: the MarketView for day t and the
portfolio's weights at the close of day t (which are themselves built from data up to t).
It returns Orders: target weights the engine executes at the next day's close.
Strategies keep no hidden state, so a decision is a pure function of (F_t, weights).
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from momentum import signals
from momentum.market import MarketView


@dataclass
class Orders:
    """Target weights (fraction of portfolio value) for tomorrow's close.

    targets: {ticker column: target weight}. Tickers not listed keep their positions,
    unless replace_all is True, in which case every position not listed goes to 0.
    """

    targets: dict[int, float] = field(default_factory=dict)
    replace_all: bool = False


class Strategy:
    name = "strategy"

    def decide(self, view: MarketView, weights: np.ndarray) -> Orders | None:
        raise NotImplementedError


def _exits_for_index_leavers(view: MarketView, weights: np.ndarray) -> dict[int, float]:
    """A held stock that is no longer in the index is sold at the next close."""
    return {int(j): 0.0 for j in np.flatnonzero((weights != 0) & ~view.member)}


class TrendFollowing(Strategy):
    """Strategy A: 50/200-day moving-average crossover, each stock long or short on its own trend.

    - Last trading day of each month: reset to equal size, w = +/- gross / N over eligible stocks.
      Net exposure floats with the number of up- vs down-trending stocks.
    - Other days (check='daily'): a held stock whose averages have crossed is reversed at the
      same size. check='monthly' only resets at month-end.
    - Any day: a stock that left the index is sold.
    """

    def __init__(self, short: int = 50, long: int = 200, check: str = "daily", gross: float = 1.0):
        self.short, self.long, self.check, self.gross = short, long, check, gross
        self.name = f"A_ma{short}_{long}_{check}"

    def decide(self, view: MarketView, weights: np.ndarray) -> Orders | None:
        if view.is_month_end:
            direction, _ = signals.ma_crossover(view, self.short, self.long)
            pick = view.eligible & ~np.isnan(direction)
            n = int(pick.sum())
            if n == 0:
                return Orders({}, replace_all=True)
            return Orders({int(j): self.gross * direction[j] / n for j in np.flatnonzero(pick)}, replace_all=True)

        orders = _exits_for_index_leavers(view, weights)
        if self.check == "daily":
            direction, _ = signals.ma_crossover(view, self.short, self.long)
            held = weights != 0
            flip = held & view.member & view.has_price & ~np.isnan(direction) & (np.sign(weights) != direction)
            for j in np.flatnonzero(flip):
                orders.setdefault(int(j), -float(weights[j]))  # same size, opposite side
        return Orders(orders) if orders else None


class CrossSectionalMomentum(Strategy):
    """Strategy B: rank by 12-1 momentum; long the top tail, short the bottom tail.

    - Last trading day of each month: reset. Long the top `entry` share, short the bottom
      `entry` share, equal weight, +gross/2 and -gross/2 (long_only: +gross on the top tail).
      Fewer than `min_per_side` stocks on a side -> hold cash.
    - check='daily' (comparison version): every day, sell a long that falls out of the top
      `exit` share (short: out of the bottom `exit` share), and buy new entrants to the top /
      bottom `entry` share at the standard size gross/2 / (entry * N).
    - Any day: a stock that left the index is sold.
    Ties in momentum are broken by ticker order, so ranks are deterministic.
    """

    def __init__(self, lookback: int = 252, skip: int = 21, entry: float = 0.2, exit: float = 0.2,
                 check: str = "monthly", long_only: bool = False, min_per_side: int = 20, gross: float = 1.0):
        if exit < entry:
            raise ValueError("exit band can't be narrower than the entry band")
        self.lookback, self.skip, self.entry, self.exit = lookback, skip, entry, exit
        self.check, self.long_only, self.min_per_side, self.gross = check, long_only, min_per_side, gross
        side = "long_only" if long_only else "long_short"
        buf = f"_exit{int(exit * 100)}" if exit != entry else ""
        self.name = f"B_mom{lookback}_{skip}_top{int(entry * 100)}{buf}_{check}_{side}"

    def ranks(self, view: MarketView) -> tuple[np.ndarray, int]:
        """Rank 1..N (1 = weakest momentum) among eligible stocks; 0 where not ranked."""
        mom = signals.momentum(view, self.lookback, self.skip)
        ok = np.flatnonzero(view.eligible & ~np.isnan(mom))
        order = ok[np.lexsort((ok, mom[ok]))]  # ascending momentum, ties by ticker order
        rank = np.zeros(len(mom), dtype=int)
        rank[order] = np.arange(1, len(order) + 1)
        return rank, len(order)

    def _sizes(self, n_tail: int) -> tuple[float, float]:
        if self.long_only:
            return self.gross / n_tail, 0.0
        return self.gross / 2 / n_tail, -self.gross / 2 / n_tail

    def decide(self, view: MarketView, weights: np.ndarray) -> Orders | None:
        if view.is_month_end:
            rank, n = self.ranks(view)
            n_tail = int(round(self.entry * n))
            if n_tail < self.min_per_side:
                return Orders({}, replace_all=True)  # too few stocks: hold cash
            long_w, short_w = self._sizes(n_tail)
            targets = {int(j): long_w for j in np.flatnonzero(rank > n - n_tail)}
            if not self.long_only:
                targets.update({int(j): short_w for j in np.flatnonzero((rank >= 1) & (rank <= n_tail))})
            return Orders(targets, replace_all=True)

        orders = _exits_for_index_leavers(view, weights)
        if self.check == "daily":
            rank, n = self.ranks(view)
            n_tail, n_band = int(round(self.entry * n)), int(round(self.exit * n))
            if n_tail >= self.min_per_side:
                ranked = rank >= 1
                long_w, short_w = self._sizes(n_tail)
                held_long, held_short = weights > 0, weights < 0
                for j in np.flatnonzero(held_long & ranked & (rank <= n - n_band)):
                    orders.setdefault(int(j), 0.0)
                for j in np.flatnonzero(held_short & ranked & (rank > n_band)):
                    orders.setdefault(int(j), 0.0)
                for j in np.flatnonzero((weights == 0) & (rank > n - n_tail)):
                    orders.setdefault(int(j), long_w)
                if not self.long_only:
                    for j in np.flatnonzero((weights == 0) & ranked & (rank <= n_tail)):
                        orders.setdefault(int(j), short_w)
        return Orders(orders) if orders else None


class EqualWeightUniverse(Strategy):
    """Benchmark: every eligible stock in equal amounts, reset at each month-end; leavers sold."""

    name = "EW_universe"

    def __init__(self, gross: float = 1.0):
        self.gross = gross

    def decide(self, view: MarketView, weights: np.ndarray) -> Orders | None:
        if view.is_month_end:
            pick = np.flatnonzero(view.eligible)
            return Orders({int(j): self.gross / len(pick) for j in pick}, replace_all=True) if len(pick) else None
        orders = _exits_for_index_leavers(view, weights)
        return Orders(orders) if orders else None


def make_strategy(name: str, cfg: dict) -> Strategy:
    """Build a named strategy variant from the config."""
    a, b = cfg["strategy_a"], cfg["strategy_b"]
    gross = cfg["portfolio"]["gross_exposure"]
    common_b = dict(lookback=b["lookback_days"], skip=b["skip_days"], entry=b["entry_pct"],
                    min_per_side=b["min_stocks_per_side"], gross=gross)
    variants = {
        "A": lambda: TrendFollowing(a["short_window"], a["long_window"], check=a["check_frequency"], gross=gross),
        "A_monthly": lambda: TrendFollowing(a["short_window"], a["long_window"], check="monthly", gross=gross),
        "B": lambda: CrossSectionalMomentum(**common_b, exit=b["exit_pct"], check=b["check_frequency"]),
        "B_daily": lambda: CrossSectionalMomentum(**common_b, exit=b["entry_pct"], check="daily"),  # no buffer
        "B_daily_buffer": lambda: CrossSectionalMomentum(**common_b, exit=0.30, check="daily"),
        "B_long_only": lambda: CrossSectionalMomentum(**common_b, exit=b["exit_pct"], check=b["check_frequency"], long_only=True),
        "EW": lambda: EqualWeightUniverse(gross=gross),
    }
    if name not in variants:
        raise ValueError(f"unknown strategy {name!r}; choose from {sorted(variants)}")
    return variants[name]()
