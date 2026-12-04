"""Performance metrics and results tables.

Phase 1 adds the table writer and annualised return. The strategy metrics (Sharpe,
t-stat, alpha/beta, drawdown, IC) are added in Phase 2.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from momentum.config import PROJECT_ROOT

TABLE_DIR = PROJECT_ROOT / "results" / "tables"


def annual_return(daily: pd.Series, days_per_year: int = 252) -> float:
    """Compound annual growth rate of a daily return series."""
    daily = daily.dropna()
    if daily.empty:
        return np.nan
    growth = float((1 + daily).prod())
    return growth ** (days_per_year / len(daily)) - 1


def write_table(df: pd.DataFrame, name: str, index: bool = False, floatfmt: str = "{:,.4f}") -> Path:
    """Save a results table as .csv (for analysis) and .md (for the README). Never edited by hand."""
    TABLE_DIR.mkdir(parents=True, exist_ok=True)
    csv_path = TABLE_DIR / f"{name}.csv"
    df.to_csv(csv_path, index=index)
    (TABLE_DIR / f"{name}.md").write_text(to_markdown(df, index=index, floatfmt=floatfmt))
    return csv_path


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
