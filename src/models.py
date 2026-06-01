"""Canonical data models for the portfolio analyzer.

Every broker CSV row is normalized into a `Transaction`. Current positions
(from the snapshot export) are represented as `Holding`. Keeping these two
shapes canonical means the rest of the app never touches broker-specific quirks.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from enum import Enum


class TxnType(str, Enum):
    """Normalized transaction types across all broker activity rows."""

    BUY = "BUY"            # equity/ETF purchase
    SELL = "SELL"          # equity/ETF sale
    DIV = "DIV"            # dividend (typically reinvested -> DRIP)
    SPLIT = "SPLIT"        # stock split (share quantity adjustment)
    INTEREST = "INTEREST"  # cash interest income
    OPT_BUY = "OPT_BUY"    # option bought to open
    OPT_SELL = "OPT_SELL"  # option sold to close
    OPT_EXPIRE = "OPT_EXPIRE"  # option expired (no cash flow)
    OTHER = "OTHER"        # anything we don't model explicitly


@dataclass
class Transaction:
    """A single normalized account activity row.

    Sign conventions for `amount` (cash impact on the account):
      - negative  -> cash left the account (a buy, a fee)
      - positive  -> cash entered the account (a sale, interest, dividend cash)
    DRIP dividends are recorded as DIV with the reinvested share `quantity`;
    they are treated as internal (not external XIRR cash flows) downstream.
    """

    date: date
    symbol: str
    type: TxnType
    quantity: float = 0.0
    price: float = 0.0
    amount: float = 0.0
    commission: float = 0.0
    is_option: bool = False
    description: str = ""
    raw_activity_type: str = ""  # original broker label, for audit/debug

    @property
    def signed_quantity(self) -> float:
        """Share count change to a position (sells/expiries reduce)."""
        if self.type in (TxnType.SELL, TxnType.OPT_SELL):
            return -abs(self.quantity)
        return self.quantity


@dataclass
class Holding:
    """A current position from the snapshot export."""

    symbol: str
    quantity: float
    avg_cost: float          # E*TRADE "Price Paid" = weighted-avg cost basis
    last_price_etrade: float = 0.0   # broker-reported last price (fallback)
    etrade_value: float = 0.0        # broker-reported market value
    etrade_total_gain: float = 0.0   # broker-reported total gain $
    is_cusip: bool = False           # symbol is a CUSIP, not a yfinance ticker

    @property
    def cost_basis(self) -> float:
        """Total invested capital still held in this position."""
        return self.quantity * self.avg_cost


@dataclass
class Portfolio:
    """Container the app threads through session_state."""

    transactions: list[Transaction] = field(default_factory=list)
    holdings: list[Holding] = field(default_factory=list)
    cash: float = 0.0
    snapshot_asof: date | None = None

    @property
    def symbols(self) -> list[str]:
        """Tradable equity/ETF symbols among current holdings (no CUSIPs)."""
        return [h.symbol for h in self.holdings if not h.is_cusip]
