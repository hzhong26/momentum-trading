"""Day-by-day backtest engine.

Each trading day t, in this order:
  1. Update prices: every position moves with day t's return; cash earns the T-bill rate.
  2. Charge borrowing costs on short positions.
     2b. A held stock delisted before day t (the market data says so, e.g. after a buyout) is paid
     out in cash at its last price, with no trading cost, and any order for it is dropped.
  3. Execute the orders decided at the close of t-1, at day t's close, and charge trading costs.
     A stock with no price today can't trade: its order waits for the next price.
  4. Record value, exposures, turnover and costs.
  5. Decide: the strategy gets the information gate's view of day t (F_t) plus today's
     weights, and returns orders for tomorrow.

So a decision made from F_t is executed at the close of t+1 and first earns the move from
t+1 to t+2. This timing lives here only; no strategy can change it.

fill="open" is a sensitivity check (EXP-022): orders decided at the close of t-1 fill at day
t's open instead. Step 1 then moves positions only from yesterday's close to today's open,
step 3 fills at the open, and the rest of the day's move (open to close) follows the trades.
Interest and the borrow fee stay where they are, before the trades. A stock with no usable
open that day fills at its close, as in the default. Strategies still see closes only.

Accounting: holdings in dollars plus cash; portfolio value V = cash + sum(holdings).
Short sales add their proceeds to cash, and all cash earns the T-bill rate, so the
return above the risk-free rate equals sum(w * (r - rf)). The borrow fee is charged on
short value.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from momentum.market import MarketData
from momentum.portfolio import Orders, Strategy


@dataclass(frozen=True)
class Costs:
    trade_bps: float = 10.0     # one-way, per unit of value traded
    borrow_annual: float = 0.01  # per year, on short value

    @classmethod
    def from_config(cls, cfg: dict, scenario: str | None = None) -> "Costs":
        s = cfg["costs"]["scenarios"][scenario or cfg["costs"]["scenario"]]
        return cls(trade_bps=s["trade_bps"], borrow_annual=s["borrow_annual"])


@dataclass
class BacktestResult:
    name: str
    daily: pd.DataFrame          # one row per day: return, rf, exposures, turnover, costs, contributions
    trades: pd.DataFrame         # one row per closed trade
    decisions: list = field(default_factory=list)  # (date, Orders) if recorded
    weights: pd.DataFrame | None = None

    @property
    def returns(self) -> pd.Series:
        return self.daily["return"]

    @property
    def excess(self) -> pd.Series:
        return self.daily["return"] - self.daily["rf"]


def run_backtest(
    market: MarketData,
    strategy: Strategy,
    start,
    end,
    rf: pd.Series,
    costs: Costs = Costs(),
    record_decisions: bool = False,
    record_weights: bool = False,
    fill: str = "close",
) -> BacktestResult:
    """Run `strategy` with results from `start` to `end` (first decision at the close before start).

    fill: "close" (the default: next day's close) or "open" (next day's open, see the module notes).
    """
    dates = market.dates
    i_start = int(dates.searchsorted(pd.Timestamp(start)))
    i_end = int(dates.searchsorted(pd.Timestamp(end), side="right")) - 1
    if i_start < 1 or i_end < i_start:
        raise ValueError("need at least one trading day before start, and end after start")

    px_val = market.valuation_prices()
    tradable = market.tradable()
    last_trade = market.last_trade_days()
    with np.errstate(invalid="ignore", divide="ignore"):
        rets = np.nan_to_num(px_val[1:] / px_val[:-1] - 1, nan=0.0)
    rets = np.vstack([np.zeros(px_val.shape[1]), rets])
    if fill == "close":
        fill_px, after = px_val, None
    elif fill == "open":
        opn = market.open_prices()
        fill_px = np.where(np.isfinite(opn) & tradable, opn, px_val)  # no usable open: fill at the close
        with np.errstate(invalid="ignore", divide="ignore"):
            rets = np.nan_to_num(fill_px[1:] / px_val[:-1] - 1, nan=0.0)  # yesterday's close -> today's fill
            after = np.nan_to_num(px_val / fill_px - 1, nan=0.0)          # today's fill -> today's close
        rets = np.vstack([np.zeros(px_val.shape[1]), rets])
    else:
        raise ValueError(f"fill must be 'close' or 'open', got {fill!r}")
    rf_arr = rf.reindex(dates).to_numpy(dtype=float)
    c = costs.trade_bps / 1e4
    borrow_daily = costs.borrow_annual / 252

    k = len(market.tickers)
    hold = np.zeros(k)
    cash = 1.0
    weights = np.zeros(k)
    pending: dict[int, float] = {}
    open_trades: dict[int, tuple[int, float, int]] = {}  # col -> (entry day index, entry price, side)
    closed: list[tuple] = []
    rows = []
    decisions = []
    wrec = [] if record_weights else None

    def submit(orders: Orders | None, day: int) -> None:
        nonlocal pending
        if orders is None:
            return
        if orders.replace_all:
            pending = {int(j): 0.0 for j in np.flatnonzero(hold != 0)}
        pending.update(orders.targets)
        if record_decisions:
            decisions.append((dates[day], orders))

    submit(strategy.decide(market.view(i_start - 1), weights), i_start - 1)

    for i in range(i_start, i_end + 1):
        r = rets[i]
        v_prev = cash + hold.sum()
        long_c = float((hold[hold > 0] * r[hold > 0]).sum()) / v_prev
        short_c = float((hold[hold < 0] * r[hold < 0]).sum()) / v_prev

        hold = hold * (1 + r)                                   # 1. prices move
        cash *= 1 + rf_arr[i]
        borrow = borrow_daily * float(-hold[hold < 0].sum())    # 2. borrow fee
        cash -= borrow

        for j in np.flatnonzero(last_trade < i):                # 2b. delisted: paid out at the last price
            if hold[j] != 0:
                e_day, e_px, side = open_trades.pop(j)
                closed.append((j, e_day, i, side, e_px, px_val[i, j], "delisted"))
                cash += hold[j]
                hold[j] = 0.0
            pending.pop(int(j), None)

        v = cash + hold.sum()                                   # 3. execute yesterday's orders
        traded = 0.0
        trade_cost = 0.0
        for j in list(pending):
            if not tradable[i, j]:
                continue
            target = pending.pop(j) * v
            dh = target - hold[j]
            if dh == 0:
                continue
            old_side, new_side = np.sign(hold[j]), np.sign(target)
            price = fill_px[i, j]
            if old_side != 0 and new_side != old_side:          # close (exit or flip)
                e_day, e_px, side = open_trades.pop(j)
                closed.append((j, e_day, i, side, e_px, price, "flip" if new_side != 0 else "exit"))
            if new_side != 0 and new_side != old_side:          # open
                open_trades[j] = (i, price, int(new_side))
            hold[j] = target
            cash -= dh
            traded += abs(dh)
            trade_cost += c * abs(dh)
        cash -= trade_cost

        if after is not None:                                   # 3b. open fills: open -> close move
            ra = after[i]
            long_c += float((hold[hold > 0] * ra[hold > 0]).sum()) / v_prev
            short_c += float((hold[hold < 0] * ra[hold < 0]).sum()) / v_prev
            hold = hold * (1 + ra)

        v_end = cash + hold.sum()                               # 4. record
        w = hold / v_end
        rows.append((dates[i], v_end / v_prev - 1, rf_arr[i], float(w[w > 0].sum()), float(w[w < 0].sum()),
                     0.5 * traded / v, trade_cost / v_prev, borrow / v_prev, long_c, short_c, int((w > 0).sum()),
                     int((w < 0).sum())))
        if record_weights:
            wrec.append(w.copy())
        weights = w

        if i < i_end:                                           # 5. decide from F_t only
            submit(strategy.decide(market.view(i), weights), i)

    for j, (e_day, e_px, side) in open_trades.items():          # still open at the end
        closed.append((j, e_day, i_end, side, e_px, px_val[i_end, j], "open at end"))

    daily = pd.DataFrame(rows, columns=["date", "return", "rf", "long", "short", "turnover", "trade_cost",
                                        "borrow_cost", "long_contrib", "short_contrib", "n_long", "n_short"]).set_index("date")
    daily["net"] = daily["long"] + daily["short"]
    daily["gross"] = daily["long"] - daily["short"]

    trades = pd.DataFrame(closed, columns=["col", "entry_i", "exit_i", "side", "entry_price", "exit_price", "exit_reason"])
    trades.insert(0, "ticker", market.tickers[trades["col"]].to_numpy() if len(trades) else [])
    trades["entry_date"] = dates[trades["entry_i"]] if len(trades) else []
    trades["exit_date"] = dates[trades["exit_i"]] if len(trades) else []
    trades["days_held"] = trades["exit_i"] - trades["entry_i"]
    trades["side"] = np.where(trades["side"] > 0, "long", "short")
    sign = np.where(trades["side"] == "long", 1.0, -1.0)
    trades["return_after_costs"] = sign * (trades["exit_price"] / trades["entry_price"] - 1) - 2 * c
    trades = trades[["ticker", "side", "entry_date", "entry_price", "exit_date", "exit_price", "days_held",
                     "return_after_costs", "exit_reason"]]

    weights_df = pd.DataFrame(wrec, index=daily.index, columns=market.tickers) if record_weights else None
    return BacktestResult(strategy.name, daily, trades, decisions, weights_df)
