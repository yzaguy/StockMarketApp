"""Tab 2 calculations: current holdings table and allocation.

Cost basis uses E*TRADE's weighted-average "Price Paid" directly (consistent
with the broker), so no lot tracking is needed for current positions.
"""

from __future__ import annotations

import pandas as pd

from .models import Portfolio
from .prices import resolve_prices


def build_holdings_view(portfolio: Portfolio) -> tuple[pd.DataFrame, list[str]]:
    """Return (holdings_df, unpriced_symbols).

    The DataFrame has one row per holding with current quantity, average cost
    basis, live price, market value, and unrealized P&L. Symbols yfinance
    couldn't price use the broker's last price and are listed in `unpriced`.
    """
    holdings = portfolio.holdings
    if not holdings:
        return pd.DataFrame(), []

    fallback = {h.symbol: h.last_price_etrade for h in holdings}
    tradable = [h.symbol for h in holdings if not h.is_cusip]
    prices, unpriced = resolve_prices(tradable, fallback)

    # CUSIPs / untradable symbols always use the broker last price
    for h in holdings:
        if h.is_cusip:
            prices[h.symbol] = h.last_price_etrade
            if h.last_price_etrade <= 0:
                unpriced.append(h.symbol)

    rows = []
    for h in holdings:
        price = prices.get(h.symbol, h.last_price_etrade)
        market_value = h.quantity * price
        cost_basis = h.cost_basis
        pnl = market_value - cost_basis
        pnl_pct = (pnl / cost_basis * 100.0) if cost_basis else 0.0
        rows.append(
            {
                "Symbol": h.symbol,
                "Quantity": h.quantity,
                "Avg Cost": h.avg_cost,
                "Cost Basis": cost_basis,
                "Price": price,
                "Market Value": market_value,
                "Unrealized P&L": pnl,
                "P&L %": pnl_pct,
                "Priced": "broker" if h.symbol in unpriced else "live",
            }
        )

    df = pd.DataFrame(rows).sort_values("Market Value", ascending=False, ignore_index=True)

    total_value = df["Market Value"].sum()
    df["Weight %"] = (df["Market Value"] / total_value * 100.0) if total_value else 0.0
    return df, unpriced


def allocation_data(df: pd.DataFrame, cash: float) -> pd.DataFrame:
    """Allocation slices (by market value) for the donut chart, incl. cash."""
    if df.empty:
        slices = []
    else:
        slices = df[["Symbol", "Market Value"]].to_dict("records")
    if cash > 0:
        slices.append({"Symbol": "CASH", "Market Value": cash})
    return pd.DataFrame(slices)


def portfolio_totals(df: pd.DataFrame, cash: float) -> dict[str, float]:
    """Headline totals for the portfolio tab."""
    if df.empty:
        return {"market_value": cash, "cost_basis": 0.0,
                "unrealized_pnl": 0.0, "unrealized_pct": 0.0, "cash": cash}
    market_value = df["Market Value"].sum()
    cost_basis = df["Cost Basis"].sum()
    pnl = market_value - cost_basis
    return {
        "market_value": market_value + cash,
        "cost_basis": cost_basis,
        "unrealized_pnl": pnl,
        "unrealized_pct": (pnl / cost_basis * 100.0) if cost_basis else 0.0,
        "cash": cash,
    }
