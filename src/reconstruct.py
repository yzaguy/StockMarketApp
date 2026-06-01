"""Reconstruct share counts over time from current holdings + activity.

Everything here works in **current (split-adjusted) share basis**, because
yfinance always reports split-adjusted closes (its `auto_adjust` flag only
governs *dividend* adjustment, not splits). Keeping shares in the same basis as
the prices means value = shares x close is correct and continuous across a
split.

Consequences of that choice:
  * A split is a *non-event* for the current-basis share count (today's shares
    already reflect it).
  * A DRIP/buy/sell quantity is recorded in the basis *at its time*, so to
    express it in current basis we multiply by the product of every split
    ratio that occurred *after* that transaction's date.
"""

from __future__ import annotations

from datetime import date
from math import prod

import pandas as pd

from .models import Holding, Transaction, TxnType
from .parsers import parse_split_ratio


def _splits_for(txns: list[Transaction], symbol: str) -> list[tuple[date, float]]:
    """(date, ratio) for each split of `symbol`."""
    out = []
    for t in txns:
        if t.symbol == symbol and t.type == TxnType.SPLIT:
            ratio = parse_split_ratio(t.description)
            if ratio:
                out.append((t.date, ratio))
    return out


def _factor_after(splits: list[tuple[date, float]], d: date) -> float:
    """Cumulative split multiple applied *after* date `d` (1.0 if none).

    Converts a quantity recorded at date `d` into current share basis.
    """
    return prod((ratio for sd, ratio in splits if sd > d), start=1.0)


def _basis_delta(t: Transaction, factor: float) -> float:
    """Current-basis share change for a transaction (splits excluded)."""
    if t.is_option or t.type == TxnType.SPLIT:
        return 0.0
    if t.type == TxnType.DIV and t.quantity > 0:  # reinvestment leg
        return t.quantity * factor
    if t.type == TxnType.BUY:
        return t.quantity * factor
    if t.type == TxnType.SELL:
        return -abs(t.quantity) * factor
    return 0.0


def opening_positions(
    holdings: list[Holding],
    txns: list[Transaction],
    window_start: date,
) -> dict[str, float]:
    """Current-basis shares held at `window_start`, per current holding.

    Starts from today's quantity and subtracts every in-window share change
    (each expressed in current basis). Symbols with no in-window activity keep
    today's quantity.
    """
    qty = {h.symbol: h.quantity for h in holdings}
    for sym in qty:
        splits = _splits_for(txns, sym)
        for t in txns:
            if t.symbol != sym or t.date < window_start:
                continue
            qty[sym] -= _basis_delta(t, _factor_after(splits, t.date))
    return qty


def share_timeline(
    symbol: str,
    opening_qty: float,
    txns: list[Transaction],
    index: pd.DatetimeIndex,
) -> pd.Series:
    """Forward step-function of current-basis shares held across `index`.

    Begins at `opening_qty` and applies each in-window share change at its
    date. Splits are skipped (current basis already reflects them), so the
    series — paired with split-adjusted prices — is continuous through splits.
    """
    splits = _splits_for(txns, symbol)
    series = pd.Series(opening_qty, index=index, dtype=float)
    running = opening_qty
    events = sorted(
        (t for t in txns if t.symbol == symbol),
        key=lambda t: t.date,
    )
    for t in events:
        delta = _basis_delta(t, _factor_after(splits, t.date))
        if delta == 0.0:
            continue
        running += delta
        series.loc[series.index >= pd.Timestamp(t.date)] = running
    return series
