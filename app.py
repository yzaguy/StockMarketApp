"""Stock Market Portfolio Analyzer — Streamlit app.

Three tabs:
  1. Transactions — upload broker CSVs (snapshot + activity) or enter manually
  2. Portfolio    — consolidated current holdings, allocation, unrealized P&L
  3. Performance  — lifetime $ metrics, windowed XIRR, value trendline
"""

from __future__ import annotations

from datetime import date

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from src.models import Holding, Portfolio, Transaction, TxnType
from src.parsers import detect_format, parse_activity, parse_snapshot
from src.performance import (
    DEFAULT_WINDOW_START,
    lifetime_metrics,
    value_trendline,
    windowed_xirr,
)
from src.portfolio import allocation_data, build_holdings_view, portfolio_totals

st.set_page_config(page_title="Portfolio Analyzer", page_icon="📈", layout="wide")


# ---------------------------------------------------------------------------
# session state
# ---------------------------------------------------------------------------

def get_portfolio() -> Portfolio:
    if "portfolio" not in st.session_state:
        st.session_state.portfolio = Portfolio()
    return st.session_state.portfolio


def fmt_money(x: float) -> str:
    return f"${x:,.2f}"


def fmt_pct(x: float) -> str:
    return f"{x:+.2f}%"


# ---------------------------------------------------------------------------
# Tab 1 — Transactions
# ---------------------------------------------------------------------------

def tab_transactions(pf: Portfolio) -> None:
    st.subheader("Import data")
    st.caption(
        "Upload your E*TRADE **Portfolio (positions snapshot)** for current "
        "holdings, and your **Account Activity** export for dated transactions. "
        "Format is auto-detected."
    )

    uploads = st.file_uploader(
        "Upload one or more CSV files",
        type=["csv"],
        accept_multiple_files=True,
        key="uploader",
    )
    if uploads and st.button("Process uploads", type="primary"):
        _process_uploads(pf, uploads)

    col_snap, col_act = st.columns(2)
    with col_snap:
        st.metric("Current holdings loaded", len(pf.holdings))
        st.metric("Cash", fmt_money(pf.cash))
    with col_act:
        st.metric("Transactions loaded", len(pf.transactions))
        if pf.snapshot_asof:
            st.metric("Snapshot as of", pf.snapshot_asof.isoformat())

    st.divider()
    _manual_entry(pf)

    st.divider()
    st.subheader("Transaction history")
    if pf.transactions:
        df = pd.DataFrame(
            {
                "Date": t.date,
                "Symbol": t.symbol,
                "Type": t.type.value,
                "Qty": t.quantity,
                "Price": t.price,
                "Amount": t.amount,
                "Commission": t.commission,
                "Option": t.is_option,
                "Description": t.description,
            }
            for t in sorted(pf.transactions, key=lambda x: x.date, reverse=True)
        )
        type_filter = st.multiselect(
            "Filter by type", sorted(df["Type"].unique()), default=[]
        )
        if type_filter:
            df = df[df["Type"].isin(type_filter)]
        st.dataframe(df, use_container_width=True, hide_index=True)
    else:
        st.info("No transactions yet — upload an activity CSV or add one manually.")


def _process_uploads(pf: Portfolio, uploads) -> None:
    summary = []
    for up in uploads:
        text = up.getvalue().decode("utf-8-sig", errors="replace")
        kind = detect_format(text)
        if kind == "snapshot":
            holdings, cash, asof = parse_snapshot(text)
            pf.holdings = holdings
            pf.cash = cash
            pf.snapshot_asof = asof
            summary.append(f"📊 {up.name}: {len(holdings)} holdings, cash {fmt_money(cash)}")
        elif kind == "activity":
            txns = parse_activity(text)
            # replace activity-sourced txns but keep manual ones
            manual = [t for t in pf.transactions if t.raw_activity_type == "MANUAL"]
            pf.transactions = txns + manual
            summary.append(f"🧾 {up.name}: {len(txns)} transactions")
        else:
            summary.append(f"⚠️ {up.name}: unrecognized format — skipped")
    for line in summary:
        st.success(line)


def _manual_entry(pf: Portfolio) -> None:
    st.subheader("Manual entry")
    tab_txn, tab_hold = st.tabs(["Add transaction", "Add / update holding"])

    with tab_txn:
        with st.form("manual_txn", clear_on_submit=True):
            c1, c2, c3 = st.columns(3)
            d = c1.date_input("Date", value=date.today())
            sym = c2.text_input("Symbol").strip().upper()
            ttype = c3.selectbox("Type", [t.value for t in TxnType])
            c4, c5, c6 = st.columns(3)
            qty = c4.number_input("Quantity", value=0.0, step=1.0, format="%.4f")
            price = c5.number_input("Price", value=0.0, step=0.01, format="%.4f")
            comm = c6.number_input("Commission", value=0.0, step=0.01, format="%.2f")
            submitted = st.form_submit_button("Add transaction", type="primary")
            if submitted and sym:
                tt = TxnType(ttype)
                # amount: buys are cash out, sells are cash in
                gross = qty * price
                amount = -gross - comm if tt in (TxnType.BUY, TxnType.OPT_BUY) else gross - comm
                pf.transactions.append(
                    Transaction(
                        date=d, symbol=sym, type=tt, quantity=qty, price=price,
                        amount=amount, commission=comm,
                        is_option=tt in (TxnType.OPT_BUY, TxnType.OPT_SELL, TxnType.OPT_EXPIRE),
                        description="Manually entered", raw_activity_type="MANUAL",
                    )
                )
                st.success(f"Added {tt.value} {qty} {sym}")

    with tab_hold:
        with st.form("manual_hold", clear_on_submit=True):
            c1, c2 = st.columns(2)
            sym = c1.text_input("Symbol ").strip().upper()
            qty = c2.number_input("Quantity ", value=0.0, step=1.0, format="%.4f")
            c3, c4 = st.columns(2)
            avg = c3.number_input("Avg cost / share", value=0.0, step=0.01, format="%.4f")
            last = c4.number_input("Last price (fallback)", value=0.0, step=0.01, format="%.4f")
            submitted = st.form_submit_button("Save holding", type="primary")
            if submitted and sym:
                existing = next((h for h in pf.holdings if h.symbol == sym), None)
                if existing:
                    existing.quantity = qty
                    existing.avg_cost = avg
                    existing.last_price_etrade = last
                else:
                    pf.holdings.append(
                        Holding(symbol=sym, quantity=qty, avg_cost=avg,
                                last_price_etrade=last)
                    )
                st.success(f"Saved holding {sym}")


# ---------------------------------------------------------------------------
# Tab 2 — Portfolio
# ---------------------------------------------------------------------------

def tab_portfolio(pf: Portfolio) -> None:
    if not pf.holdings:
        st.info("Upload a positions snapshot (Tab 1) to see your portfolio.")
        return

    if st.button("🔄 Refresh live prices"):
        st.cache_data.clear()

    df, unpriced = build_holdings_view(pf)
    totals = portfolio_totals(df, pf.cash)

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Portfolio value", fmt_money(totals["market_value"]))
    c2.metric("Cost basis", fmt_money(totals["cost_basis"]))
    c3.metric("Unrealized P&L", fmt_money(totals["unrealized_pnl"]),
              fmt_pct(totals["unrealized_pct"]))
    c4.metric("Cash", fmt_money(totals["cash"]))

    if unpriced:
        st.warning(
            "Using broker's last price (yfinance had no live data) for: "
            + ", ".join(sorted(set(unpriced)))
        )

    left, right = st.columns([3, 2])
    with left:
        st.subheader("Holdings")
        st.dataframe(
            df.drop(columns=["Priced"]),
            use_container_width=True, hide_index=True,
            column_config={
                "Quantity": st.column_config.NumberColumn(format="%.4f"),
                "Avg Cost": st.column_config.NumberColumn(format="$%.2f"),
                "Cost Basis": st.column_config.NumberColumn(format="$%.2f"),
                "Price": st.column_config.NumberColumn(format="$%.2f"),
                "Market Value": st.column_config.NumberColumn(format="$%.2f"),
                "Unrealized P&L": st.column_config.NumberColumn(format="$%.2f"),
                "P&L %": st.column_config.NumberColumn(format="%.2f%%"),
                "Weight %": st.column_config.NumberColumn(format="%.2f%%"),
            },
        )
    with right:
        st.subheader("Allocation")
        alloc = allocation_data(df, pf.cash)
        fig = px.pie(alloc, names="Symbol", values="Market Value", hole=0.45)
        fig.update_traces(textposition="inside", textinfo="percent+label")
        fig.update_layout(showlegend=False, margin=dict(t=10, b=10, l=10, r=10))
        st.plotly_chart(fig, use_container_width=True)


# ---------------------------------------------------------------------------
# Tab 3 — Performance
# ---------------------------------------------------------------------------

def tab_performance(pf: Portfolio) -> None:
    if not pf.holdings:
        st.info("Upload a positions snapshot (Tab 1) to see performance.")
        return

    df, _ = build_holdings_view(pf)
    m = lifetime_metrics(pf, df)

    c1, c2, c3 = st.columns(3)
    c1.metric("Total lifetime investment", fmt_money(m["total_invested"]))
    c2.metric("Current portfolio value", fmt_money(m["current_value"]))
    c3.metric("Total proceeds from sales", fmt_money(m["proceeds"]),
              help="Gross sale proceeds captured in the activity window (incl. options).")

    c4, c5, c6 = st.columns(3)
    c4.metric("Total returns", fmt_money(m["total_return"]), fmt_pct(m["total_return_pct"]),
              help="Unrealized gain on holdings + dividends received + net realized options.")
    c5.metric("Dividends received", fmt_money(m["dividends"]),
              help="Cash dividends in the activity window (reinvested via DRIP).")

    with st.spinner("Computing XIRR…"):
        xirr = windowed_xirr(pf, df)
    xirr_val = xirr["xirr"]
    c6.metric(
        "XIRR (since Jan 2025)",
        fmt_pct(xirr_val * 100) if xirr_val is not None else "N/A",
        help=(
            f"Money-weighted annualized return from "
            f"{xirr['window_start']} to {xirr['as_of']}. "
            f"Opening value {fmt_money(xirr['opening_value'])}, "
            f"closing {fmt_money(xirr['closing_value'])}. "
            "Windowed because pre-2025 purchase dates aren't in the data."
        ),
    )
    if xirr["note"]:
        st.caption(f"ℹ️ {xirr['note']}")

    st.divider()
    st.subheader("Portfolio value over time")
    st.caption(
        f"Reconstructed from opening positions on {DEFAULT_WINDOW_START} forward, "
        "using actual share counts (split-adjusted) × daily close + cash. "
        "Weekly sampled."
    )
    with st.spinner("Building trendline…"):
        trend = value_trendline(pf)
    if trend.empty:
        st.warning("No historical price data available to build the trendline.")
    else:
        fig = go.Figure()
        fig.add_trace(go.Scatter(
            x=trend["date"], y=trend["value"], mode="lines",
            fill="tozeroy", line=dict(width=2),
        ))
        fig.update_layout(
            margin=dict(t=10, b=10, l=10, r=10),
            yaxis_title="Account value ($)", xaxis_title=None,
            hovermode="x unified",
        )
        st.plotly_chart(fig, use_container_width=True)


# ---------------------------------------------------------------------------
# main
# ---------------------------------------------------------------------------

def main() -> None:
    pf = get_portfolio()
    st.title("📈 Stock Market Portfolio Analyzer")
    t1, t2, t3 = st.tabs(["📥 Transactions", "💼 Portfolio", "📊 Performance"])
    with t1:
        tab_transactions(pf)
    with t2:
        tab_portfolio(pf)
    with t3:
        tab_performance(pf)


if __name__ == "__main__":
    main()
