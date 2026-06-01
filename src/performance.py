"""Tab 3 calculations: lifetime dollar metrics, windowed XIRR, value trendline.

Data reality (see project plan): the activity log starts 2024-12-31, but the
core positions were bought earlier. So:

  * Lifetime *dollar* metrics come from cost basis (which already encodes all
    pre-window purchases) + current market value.
  * XIRR and the trendline are *windowed* — computed from the window start
    (default 2025-01-01) forward, where we have complete activity.

XIRR model: the account is treated as a fund. With no external contributions or
withdrawals in the window (none appear in the export), money-weighted return is
fully determined by opening vs. closing total account value. Option trades,
DRIP, and interest are all *internal* cash<->position moves and are captured by
reconstructing the opening cash balance from the net activity:

    opening_cash = closing_cash - sum(all in-window activity amounts)
"""

from __future__ import annotations

from datetime import date

import pandas as pd
import pyxirr

from .models import Portfolio, TxnType
from .prices import get_historical_closes
from .reconstruct import opening_positions, share_timeline

DEFAULT_WINDOW_START = date(2025, 1, 1)


# ---------------------------------------------------------------------------
# lifetime dollar metrics
# ---------------------------------------------------------------------------

def lifetime_metrics(
    portfolio: Portfolio, holdings_df: pd.DataFrame
) -> dict[str, float]:
    """Headline metric-card values.

    'Lifetime' dollar figures rely on cost basis; realized proceeds and
    dividends are necessarily windowed (only what the activity log captures).
    """
    cost_basis = float(holdings_df["Cost Basis"].sum()) if not holdings_df.empty else 0.0
    holdings_value = float(holdings_df["Market Value"].sum()) if not holdings_df.empty else 0.0
    current_value = holdings_value + portfolio.cash

    txns = portfolio.transactions
    # dividend cash legs: a dividend row with no share quantity (the income leg)
    dividends = sum(
        t.amount for t in txns
        if t.type == TxnType.DIV and t.quantity == 0 and t.amount > 0
    )
    # gross proceeds from sales (windowed): equity + option sells
    proceeds = sum(
        t.amount for t in txns
        if t.type in (TxnType.SELL, TxnType.OPT_SELL) and t.amount > 0
    )
    # net realized from option round-trips (windowed)
    options_net = sum(
        t.amount for t in txns if t.is_option
    )

    unrealized = holdings_value - cost_basis
    total_return = unrealized + dividends + options_net
    total_return_pct = (total_return / cost_basis * 100.0) if cost_basis else 0.0

    return {
        "total_invested": cost_basis,
        "current_value": current_value,
        "total_return": total_return,
        "total_return_pct": total_return_pct,
        "dividends": dividends,
        "proceeds": proceeds,
        "options_net": options_net,
        "unrealized": unrealized,
        "cash": portfolio.cash,
    }


# ---------------------------------------------------------------------------
# windowed XIRR
# ---------------------------------------------------------------------------

def _as_of(portfolio: Portfolio) -> date:
    if portfolio.snapshot_asof:
        return portfolio.snapshot_asof
    if portfolio.transactions:
        return max(t.date for t in portfolio.transactions)
    return date.today()


def _first_closes(closes: pd.DataFrame) -> dict[str, float]:
    """First available close per symbol (≈ price at window start)."""
    out: dict[str, float] = {}
    for col in closes.columns:
        series = closes[col].dropna()
        if len(series):
            out[col] = float(series.iloc[0])
    return out


def windowed_xirr(
    portfolio: Portfolio,
    holdings_df: pd.DataFrame,
    window_start: date = DEFAULT_WINDOW_START,
) -> dict[str, object]:
    """Compute money-weighted return from window_start to as-of date.

    Returns a dict with the xirr (or None) plus the opening/closing values and
    any notes, so the UI can explain what was computed.
    """
    as_of = _as_of(portfolio)
    txns = portfolio.transactions
    opening_qty = opening_positions(portfolio.holdings, txns, window_start)

    symbols = tuple(sorted(portfolio.symbols))
    closes = get_historical_closes(symbols, window_start, as_of)
    opening_prices = _first_closes(closes)

    opening_holdings = sum(
        qty * opening_prices.get(sym, 0.0) for sym, qty in opening_qty.items()
    )
    net_cash = sum(t.amount for t in txns if t.date >= window_start)
    closing_cash = portfolio.cash
    opening_cash = closing_cash - net_cash

    opening_value = opening_holdings + opening_cash
    closing_holdings = float(holdings_df["Market Value"].sum()) if not holdings_df.empty else 0.0
    closing_value = closing_holdings + closing_cash

    result: dict[str, object] = {
        "xirr": None,
        "opening_value": opening_value,
        "closing_value": closing_value,
        "window_start": window_start,
        "as_of": as_of,
        "note": "",
    }

    if opening_value <= 0 or closing_value <= 0:
        result["note"] = "Insufficient data to compute XIRR (non-positive value)."
        return result

    try:
        rate = pyxirr.xirr(
            [window_start, as_of], [-opening_value, closing_value]
        )
        result["xirr"] = float(rate) if rate is not None else None
    except Exception as exc:  # pragma: no cover - defensive
        result["note"] = f"XIRR error: {exc}"
    return result


# ---------------------------------------------------------------------------
# portfolio value trendline
# ---------------------------------------------------------------------------

def value_trendline(
    portfolio: Portfolio,
    window_start: date = DEFAULT_WINDOW_START,
    sample: str = "W",
) -> pd.DataFrame:
    """Reconstruct total account value over time (holdings + cash).

    For each tradable symbol we build an actual-shares step function and
    multiply by the unadjusted daily close, then add a reconstructed cash
    series. Sampled (default weekly) for a light chart. Returns a DataFrame
    with columns [date, value].
    """
    as_of = _as_of(portfolio)
    txns = portfolio.transactions
    symbols = tuple(sorted(portfolio.symbols))
    closes = get_historical_closes(symbols, window_start, as_of)
    if closes.empty:
        return pd.DataFrame(columns=["date", "value"])

    index = closes.index
    opening_qty = opening_positions(portfolio.holdings, txns, window_start)

    holdings_value = pd.Series(0.0, index=index)
    for sym in closes.columns:
        shares = share_timeline(sym, opening_qty.get(sym, 0.0), txns, index)
        holdings_value = holdings_value.add(shares * closes[sym], fill_value=0.0)

    # reconstruct cash over time: opening cash + cumulative activity amounts
    net_cash = sum(t.amount for t in txns if t.date >= window_start)
    opening_cash = portfolio.cash - net_cash
    cash_series = pd.Series(opening_cash, index=index)
    for t in sorted((t for t in txns if t.date >= window_start), key=lambda t: t.date):
        cash_series.loc[cash_series.index >= pd.Timestamp(t.date)] += t.amount

    total = holdings_value + cash_series
    if sample:
        total = total.resample(sample).last().dropna()
    out = total.reset_index()
    out.columns = ["date", "value"]
    return out
