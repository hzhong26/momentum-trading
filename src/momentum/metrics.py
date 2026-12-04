"""Performance metrics and results tables.

These are evaluation, done after the fact, so unlike trading decisions they may use the
whole period (including future returns, e.g. for the information coefficient).
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import statsmodels.api as sm
from scipy import stats

from momentum.config import PROJECT_ROOT

TABLE_DIR = PROJECT_ROOT / "results" / "tables"
DAYS = 252


def annual_return(daily: pd.Series, days_per_year: int = DAYS) -> float:
    """Compound annual growth rate of a daily return series."""
    daily = daily.dropna()
    if daily.empty:
        return np.nan
    growth = float((1 + daily).prod())
    return growth ** (days_per_year / len(daily)) - 1


def sharpe(excess_daily: pd.Series) -> float:
    """Annualised Sharpe ratio: mean / std of daily returns above the risk-free rate, x sqrt(252)."""
    x = excess_daily.dropna()
    return float(x.mean() / x.std() * np.sqrt(DAYS)) if x.std() > 0 else np.nan


def sortino(excess_daily: pd.Series) -> float:
    x = excess_daily.dropna()
    downside = np.sqrt((np.minimum(x, 0) ** 2).mean())
    return float(x.mean() / downside * np.sqrt(DAYS)) if downside > 0 else np.nan


def monthly(daily: pd.Series) -> pd.Series:
    """Compound daily returns into calendar-month returns."""
    return (1 + daily).groupby(daily.index.to_period("M")).prod() - 1


def newey_west_tstat(x: pd.Series, lags: int) -> float:
    """t-stat of the mean, with Newey-West (autocorrelation-robust) standard errors."""
    x = x.dropna().to_numpy()
    fit = sm.OLS(x, np.ones(len(x))).fit(cov_type="HAC", cov_kwds={"maxlags": lags})
    return float(fit.tvalues[0])


def _cautious(plain: float, newey_west: float) -> float:
    """The t-stat closer to zero. Newey-West usually lowers a t-stat, but when returns tend
    to alternate (negative autocorrelation) it raises it; a correction should never make a
    result look more convincing than the plain calculation, so take the smaller one."""
    return plain if abs(plain) < abs(newey_west) else newey_west


def cautious_tstat(x: pd.Series, lags: int) -> float:
    """t-stat of the mean: the more conservative of the plain and the Newey-West t-stat."""
    x = x.dropna()
    plain = float(x.mean() / (x.std() / np.sqrt(len(x))))
    return _cautious(plain, newey_west_tstat(x, lags))


def alpha_beta(excess: pd.Series, market_excess: pd.Series, lags: int = 5) -> dict:
    """Regress daily excess returns on the market's: alpha (annualised), its t-stat, and beta.

    The alpha t-stat is the more conservative of the plain and the Newey-West version.
    """
    df = pd.concat([excess, market_excess], axis=1, keys=["y", "m"]).dropna()
    X = sm.add_constant(df["m"])
    nw = sm.OLS(df["y"], X).fit(cov_type="HAC", cov_kwds={"maxlags": lags})
    plain = sm.OLS(df["y"], X).fit()
    return {"alpha": float(nw.params["const"] * DAYS),
            "alpha_t": _cautious(float(plain.tvalues["const"]), float(nw.tvalues["const"])),
            "beta": float(nw.params["m"])}


def max_drawdown(daily: pd.Series) -> dict:
    """Largest peak-to-trough fall in value, with its peak, trough and recovery dates."""
    value = (1 + daily.fillna(0)).cumprod()
    peak = value.cummax().clip(lower=1.0)  # start from $1 before day 1, so a first-day loss counts
    dd = value / peak - 1
    trough = dd.idxmin()
    before = value.loc[:trough]
    peak_value = max(1.0, float(before.max()))
    peak_date = before.idxmax() if before.max() >= 1.0 else value.index[0]  # index[0]: the start
    after = value.loc[trough:]
    recovered = after[after >= peak_value]
    return {"max_drawdown": float(min(dd.min(), 0.0)), "dd_peak": peak_date, "dd_trough": trough,
            "dd_recovery": recovered.index[0] if len(recovered) else pd.NaT}


def trade_stats(trades: pd.DataFrame, years: float, whipsaw_days: int = 10) -> dict:
    t = trades[trades["exit_reason"] != "open at end"]
    wins, losses = t[t["return_after_costs"] > 0], t[t["return_after_costs"] <= 0]
    return {
        "trades_per_year": len(t) / years,
        "avg_days_held": float(t["days_held"].mean()) if len(t) else np.nan,
        "pct_trades_profitable": len(wins) / len(t) if len(t) else np.nan,
        "avg_win": float(wins["return_after_costs"].mean()) if len(wins) else np.nan,
        "avg_loss": float(losses["return_after_costs"].mean()) if len(losses) else np.nan,
        "whipsaws": int(((t["exit_reason"] == "flip") & (t["days_held"] <= whipsaw_days)).sum()),
    }


def size_adjusted(daily: pd.DataFrame) -> pd.Series:
    """Daily returns rescaled to an average size (gross exposure) of 1.0x.

    The return above the risk-free rate is divided by the strategy's average gross exposure,
    then the risk-free rate is added back. Strategies that hold more money on average (e.g.
    B daily-with-buffer at ~1.18x) can then be compared fairly on return, volatility,
    drawdown and costs. Sharpe and t-stat need no adjustment: they don't depend on size.
    """
    g = daily["gross"].mean()
    return daily["rf"] + (daily["return"] - daily["rf"]) / g if g > 0 else daily["return"]


def summarize(result, market_excess: pd.Series, gross_result=None, nw_lags: int = 3,
              luck_t: float = 2.0, whipsaw_days: int = 10) -> dict:
    """All headline and secondary metrics for one backtest (net of the costs it was run with)."""
    d = result.daily
    excess = d["return"] - d["rf"]
    years = len(d) / DAYS
    size = float(d["gross"].mean())
    ann = annual_return(d["return"])
    mdd = max_drawdown(d["return"])
    adj = size_adjusted(d)
    cost_drag = (annual_return(gross_result.daily["return"]) - ann) if gross_result is not None else np.nan
    t_stat = cautious_tstat(monthly(d["return"]) - monthly(d["rf"]), nw_lags)
    out = {
        "strategy": result.name,
        "start": d.index[0].date(), "end": d.index[-1].date(),
        "net_sharpe": sharpe(excess),
        "t_stat": t_stat,
        "likely_luck": "Yes" if abs(t_stat) < luck_t else "No",
        **alpha_beta(excess, market_excess.reindex(d.index)),
        "annual_return": ann,
        "volatility": float(d["return"].std() * np.sqrt(DAYS)),
        **mdd,
        "turnover_per_year": float(d["turnover"].sum() / years),
        "trading_cost_per_year": float(d["trade_cost"].sum() / years),
        "borrow_cost_per_year": float(d["borrow_cost"].sum() / years),
        "cost_drag_per_year": cost_drag,
        # stock P&L of each side per year, before trading costs, borrow and interest on cash
        "long_side_return": float(d["long_contrib"].mean() * DAYS),
        "short_side_return": float(d["short_contrib"].mean() * DAYS),
        "avg_net_exposure": float(d["net"].mean()),
        "avg_size": size,
        # Same figures rescaled to an average size of 1.0x (see size_adjusted)
        "annual_return_size_adj": annual_return(adj),
        "volatility_size_adj": float(adj.std() * np.sqrt(DAYS)),
        "max_drawdown_size_adj": max_drawdown(adj)["max_drawdown"],
        "trading_cost_per_year_size_adj": float(d["trade_cost"].sum() / years / size) if size > 0 else np.nan,
        "cost_drag_per_year_size_adj": cost_drag / size if size > 0 else np.nan,
        "sortino": sortino(excess),
        "calmar": ann / abs(mdd["max_drawdown"]) if mdd["max_drawdown"] < 0 else np.nan,
        "pct_positive_months": float((monthly(d["return"]) > 0).mean()),
        **trade_stats(result.trades, years, whipsaw_days),
    }
    return out


def summarize_returns(name: str, returns: pd.Series, rf: pd.Series, market_excess: pd.Series,
                      nw_lags: int = 3, luck_t: float = 2.0) -> dict:
    """Metrics for a plain return series with no trades (e.g. SPY buy-and-hold)."""
    rf = rf.reindex(returns.index)
    excess = returns - rf
    t_stat = cautious_tstat(monthly(returns) - monthly(rf), nw_lags)
    ann = annual_return(returns)
    mdd = max_drawdown(returns)
    return {
        "strategy": name, "start": returns.index[0].date(), "end": returns.index[-1].date(),
        "net_sharpe": sharpe(excess), "t_stat": t_stat, "likely_luck": "Yes" if abs(t_stat) < luck_t else "No",
        **alpha_beta(excess, market_excess.reindex(returns.index)),
        "annual_return": ann, "volatility": float(returns.std() * np.sqrt(DAYS)), **mdd,
        "avg_net_exposure": 1.0, "avg_size": 1.0, "annual_return_size_adj": ann,
        "volatility_size_adj": float(returns.std() * np.sqrt(DAYS)), "max_drawdown_size_adj": mdd["max_drawdown"],
        "sortino": sortino(excess), "calmar": ann / abs(mdd["max_drawdown"]) if mdd["max_drawdown"] < 0 else np.nan,
        "pct_positive_months": float((monthly(returns) > 0).mean()),
    }


def signal_summary(diag: pd.DataFrame) -> dict:
    """Mean IC, its t-stat, how often it was positive, and average next-month return by quintile."""
    ic = diag["ic"].dropna()
    q = diag[[c for c in diag.columns if c.startswith("q")]].mean()
    return {"mean_ic": float(ic.mean()), "ic_t_stat": float(ic.mean() / (ic.std() / np.sqrt(len(ic)))),
            "pct_months_ic_positive": float((ic > 0).mean()), "months": len(ic),
            **{f"{k}_avg_next_month": float(v) for k, v in q.items()},
            "top_minus_bottom": float(q.iloc[-1] - q.iloc[0])}


def signal_diagnostics(market, signal_fn, start, end, n_groups: int = 5) -> pd.DataFrame:
    """Information coefficient and quintile returns of a signal, month by month.

    At each month-end t the signal is computed from the gated view of day t (F_t). It is
    compared with each stock's realised return from the close of t+1 (when a trade would be
    made) to the close of the day after the next month-end. Uses future returns by design:
    this is evaluation, not a trading decision.
    """
    dates = market.dates
    months = dates.to_period("M")
    month_ends = np.flatnonzero(np.append(months[1:] != months[:-1], True))
    start, end = pd.Timestamp(start), pd.Timestamp(end)
    px = market.valuation_prices()
    rows = []
    # A month counts if its trade (close a+1) and the end of its forward return (close b+1)
    # both fall inside [start, end], so no return from outside the period is used.
    for a, b in zip(month_ends[:-1], month_ends[1:]):
        if b + 1 >= len(dates) or dates[a + 1] < start or dates[b + 1] > end:
            continue
        view = market.view(a)
        s = signal_fn(view)
        fwd = px[b + 1] / px[a + 1] - 1
        ok = view.eligible & ~np.isnan(s) & ~np.isnan(fwd)
        if ok.sum() < 5 * n_groups:
            continue
        ic = stats.spearmanr(s[ok], fwd[ok]).statistic
        groups = pd.qcut(pd.Series(s[ok]).rank(method="first"), n_groups, labels=False)
        q = pd.Series(fwd[ok]).groupby(groups.to_numpy()).mean()
        rows.append({"date": dates[a], "ic": ic, **{f"q{g + 1}": q.get(g, np.nan) for g in range(n_groups)}})
    return pd.DataFrame(rows).set_index("date")


def write_table(df: pd.DataFrame, name: str, index: bool = False, floatfmt: str = "{:,.4f}",
                display: pd.DataFrame | None = None) -> Path:
    """Save a results table as .csv (exact numbers, for analysis) and .md (for the README).

    `display` is an optional formatted copy (e.g. "+1.2%") used for the .md file only.
    Tables are always written by code, never edited by hand.
    """
    TABLE_DIR.mkdir(parents=True, exist_ok=True)
    csv_path = TABLE_DIR / f"{name}.csv"
    df.to_csv(csv_path, index=index)
    md_df = display if display is not None else df
    (TABLE_DIR / f"{name}.md").write_text(to_markdown(md_df, index=index, floatfmt=floatfmt))
    return csv_path


def fmt_pct(x, signed: bool = True, digits: int = 1) -> str:
    if x is None or pd.isna(x):
        return "–"
    return f"{x:+.{digits}%}" if signed else f"{x:.{digits}%}"


def fmt_num(x, digits: int = 2) -> str:
    return "–" if x is None or pd.isna(x) else f"{x:.{digits}f}"


def to_markdown(df: pd.DataFrame, index: bool = False, floatfmt: str = "{:,.4f}") -> str:
    out = df.reset_index() if index else df

    def fmt(v):
        if v is None or (isinstance(v, float) and np.isnan(v)):
            return "–"
        if isinstance(v, (float, np.floating)):
            return floatfmt.format(v)
        if isinstance(v, pd.Timestamp):
            return v.date().isoformat()
        return str(v).replace("|", "\\|")

    header = "| " + " | ".join(str(c) for c in out.columns) + " |"
    sep = "|" + "|".join("---" for _ in out.columns) + "|"
    rows = ["| " + " | ".join(fmt(v) for v in row) + " |" for row in out.itertuples(index=False)]
    return "\n".join([header, sep, *rows]) + "\n"
