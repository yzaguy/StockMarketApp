# 📈 Stock Market Portfolio Analyzer

A Streamlit app that turns your E\*TRADE / Morgan Stanley CSV exports into a
consolidated portfolio view with live prices, allocation, and money-weighted
performance.

## Run

```powershell
uv run streamlit run app.py
```

Then open http://localhost:8501.

## Tabs

1. **Transactions** — upload your *Portfolio (positions snapshot)* CSV and your
   *Account Activity* CSV (format auto-detected), or enter transactions /
   holdings manually. Shows the full filterable activity log.
2. **Portfolio** — consolidated holdings (quantity, avg cost, live price, market
   value, unrealized P&L, weight) plus an allocation donut. Live prices via
   yfinance, with a refresh button.
3. **Performance** — metric cards (total invested, current value, proceeds,
   total returns, dividends, **XIRR**) and a portfolio-value trendline.

## How the numbers work

- **Current holdings & cost basis** come from the snapshot export
  (E\*TRADE's weighted-average "Price Paid").
- **Live & historical prices** come from `yfinance`. Note: yfinance always
  *split-adjusts* its closes, so all share-count reconstruction is done in
  current (split-adjusted) basis to stay consistent with prices.
- **Lifetime dollar metrics** (invested, current value, total return) rely on
  cost basis, which already encodes pre-window purchases.
- **XIRR & trendline are windowed** (default from 2025-01-01) — the activity
  log doesn't contain the pre-2025 purchase dates needed for a true lifetime
  money-weighted return. The account is modeled as a fund: with no external
  contributions in the window, the money-weighted return is determined by
  opening vs. closing total account value (holdings + reconstructed cash).
- **Options** are included as cash flows but not shown as holdings. **DRIP**
  dividends increase share count internally and are excluded from XIRR cash
  flows. **Splits** are auto-detected and applied.

## Project layout

```
app.py                 Streamlit UI (3 tabs)
src/
  models.py            Transaction / Holding / Portfolio dataclasses
  parsers.py           section-aware CSV parsers + format detection
  prices.py            yfinance live + historical, cached, with fallback
  reconstruct.py       opening positions & share timeline (current basis)
  portfolio.py         holdings table, allocation, totals
  performance.py       lifetime metrics, windowed XIRR, value trendline
```

## Known limitations

- Pre-2025 sell history and purchase dates aren't in the exports, so lifetime
  XIRR and pre-2025 realized proceeds can't be computed (everything time-based
  is labeled "since Jan 2025").
- Delisted / unpriceable symbols (e.g. a worthless CUSIP) fall back to the
  broker's last price and are flagged in the UI.
- Data is session-only (re-upload after a refresh). SQLite persistence is an
  easy future add.
