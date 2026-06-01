"""yfinance price service: live quotes + historical closes, cached, with
graceful fallback for delisted / unpriceable symbols.

Caching uses Streamlit's `st.cache_data` when available, but the module stays
importable (and testable) outside a Streamlit run via a no-op fallback.
"""

from __future__ import annotations

from datetime import date

import pandas as pd
import yfinance as yf

try:  # cache when running inside Streamlit, no-op otherwise
    import streamlit as st

    _cache = st.cache_data
except Exception:  # pragma: no cover - exercised only outside Streamlit
    def _cache(*dargs, **dkwargs):
        def wrap(fn):
            return fn

        if dargs and callable(dargs[0]):
            return dargs[0]
        return wrap


@_cache(ttl=600, show_spinner=False)
def get_live_prices(symbols: tuple[str, ...]) -> dict[str, float]:
    """Return {symbol: last_price} for tradable symbols.

    Missing/failed symbols are simply omitted; callers fall back to the last
    broker price. `symbols` is a tuple so the cache key is hashable.
    """
    prices: dict[str, float] = {}
    if not symbols:
        return prices

    try:
        data = yf.download(
            list(symbols),
            period="5d",
            interval="1d",
            progress=False,
            group_by="ticker",
            auto_adjust=False,
            threads=True,
        )
    except Exception:
        data = None

    for sym in symbols:
        price = _extract_last_close(data, sym, single=len(symbols) == 1)
        if price is None:  # per-symbol retry for stragglers
            price = _single_last_price(sym)
        if price is not None and price > 0:
            prices[sym] = price
    return prices


def _extract_last_close(data, sym: str, single: bool) -> float | None:
    """Pull the most recent non-NaN close for `sym` from a yf.download frame."""
    if data is None or len(data) == 0:
        return None
    try:
        if single:
            series = data["Close"]
        else:
            series = data[sym]["Close"]
        series = series.dropna()
        if len(series):
            return float(series.iloc[-1])
    except (KeyError, IndexError, TypeError):
        return None
    return None


def _single_last_price(sym: str) -> float | None:
    try:
        h = yf.Ticker(sym).history(period="5d", auto_adjust=True)
        close = h["Close"].dropna()
        if len(close):
            return float(close.iloc[-1])
    except Exception:
        return None
    return None


@_cache(ttl=3600, show_spinner=False)
def get_historical_closes(
    symbols: tuple[str, ...], start: date, end: date
) -> pd.DataFrame:
    """Return a DataFrame of daily *actual* (unadjusted) closes indexed by
    date, one column per symbol. Symbols with no data are dropped.

    auto_adjust=False so prices are the real per-day close. Splits are handled
    explicitly by our share-count reconstruction (shares step up at the split
    date while the price steps down), keeping the value series continuous and
    avoiding double-adjustment.
    """
    if not symbols:
        return pd.DataFrame()

    try:
        data = yf.download(
            list(symbols),
            start=start.isoformat(),
            end=end.isoformat(),
            interval="1d",
            progress=False,
            group_by="ticker",
            auto_adjust=False,
            threads=True,
        )
    except Exception:
        return pd.DataFrame()

    if data is None or len(data) == 0:
        return pd.DataFrame()

    closes: dict[str, pd.Series] = {}
    for sym in symbols:
        try:
            series = data["Close"] if len(symbols) == 1 else data[sym]["Close"]
            series = series.dropna()
            if len(series):
                closes[sym] = series
        except (KeyError, TypeError):
            continue

    if not closes:
        return pd.DataFrame()

    df = pd.DataFrame(closes)
    df.index = pd.to_datetime(df.index).tz_localize(None)
    return df.sort_index()


def resolve_prices(
    symbols: list[str], fallback: dict[str, float]
) -> tuple[dict[str, float], list[str]]:
    """Get live prices, falling back to broker last-price where yfinance fails.

    Returns (prices, unpriced) where `unpriced` lists symbols that used the
    fallback so the UI can flag them.
    """
    live = get_live_prices(tuple(sorted(set(symbols))))
    resolved: dict[str, float] = {}
    unpriced: list[str] = []
    for sym in symbols:
        if sym in live:
            resolved[sym] = live[sym]
        else:
            resolved[sym] = fallback.get(sym, 0.0)
            unpriced.append(sym)
    return resolved, unpriced
