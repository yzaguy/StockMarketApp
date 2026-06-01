"""Section-aware parsers for the two E*TRADE / Morgan Stanley CSV exports.

Both files are multi-section: account summary blocks, header rows, data rows,
and footer disclaimers all in one file. We can't `pd.read_csv` them directly,
so we locate the real data block by its header signature and normalize each row
into the canonical models.

Quirks handled:
  - leading-dot decimals (".00", ".7560") and thousands commas ("1,061.03")
  - "--" / empty placeholders
  - CUSIPs masquerading as symbols (e.g. "33813J106")
  - CASH / TOTAL summary rows in the snapshot
  - DRIP dividend pairs (cash leg vs reinvestment share leg)
  - options rows (PUT/CALL) and stock splits ("SPLIT RATIO  6:1")
"""

from __future__ import annotations

import csv
import io
import re
from datetime import date, datetime

from .models import Holding, Transaction, TxnType

# ---------------------------------------------------------------------------
# small value coercers
# ---------------------------------------------------------------------------

_PLACEHOLDERS = {"", "--", "n/a", "na", "none"}


def num(value: str | float | None) -> float:
    """Parse a broker numeric cell into a float, tolerating its quirks.

    Returns 0.0 for blanks/placeholders. Strips $, commas, and whitespace;
    handles leading-dot decimals like ".00" which float() already accepts.
    """
    if value is None:
        return 0.0
    if isinstance(value, (int, float)):
        return float(value)
    s = value.strip().replace("$", "").replace(",", "")
    if s.lower() in _PLACEHOLDERS:
        return 0.0
    try:
        return float(s)
    except ValueError:
        return 0.0


def has_value(value: str | None) -> bool:
    """True if a cell holds a real value (not blank / placeholder)."""
    return value is not None and value.strip().lower() not in _PLACEHOLDERS


def parse_date(value: str) -> date | None:
    """Parse broker dates: MM/DD/YY (activity) or 'Jun 1 2026' (snapshot)."""
    s = value.strip()
    for fmt in ("%m/%d/%y", "%m/%d/%Y", "%b %d %Y", "%B %d %Y"):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    return None


_CUSIP_RE = re.compile(r"^[0-9A-Z]{8,9}$")


def is_cusip(symbol: str) -> bool:
    """A CUSIP looks like 9 alphanumerics with at least one digit; real
    tickers are short and all-letters. Used to flag unpriceable holdings."""
    s = symbol.strip().upper()
    return bool(_CUSIP_RE.match(s)) and any(c.isdigit() for c in s)


# ---------------------------------------------------------------------------
# format detection
# ---------------------------------------------------------------------------

def detect_format(text: str) -> str | None:
    """Return 'snapshot', 'activity', or None by sniffing header signatures."""
    head = text[:2000].lower()
    if "activity/trade date" in head or "account activity for" in head:
        return "activity"
    if "view summary" in head or "net account value" in head:
        return "snapshot"
    # fall back to column-name sniffing on the positions header
    if "last price" in head and "price paid" in head:
        return "snapshot"
    return None


def _rows(text: str) -> list[list[str]]:
    """CSV-parse text into rows, honoring quoted fields with embedded commas."""
    return list(csv.reader(io.StringIO(text)))


# ---------------------------------------------------------------------------
# snapshot parser  (PortfolioDownload.csv)
# ---------------------------------------------------------------------------

def parse_snapshot(text: str) -> tuple[list[Holding], float, date | None]:
    """Parse the positions snapshot.

    Returns (holdings, cash, as_of_date). Excludes CASH and TOTAL summary
    rows from holdings; cash is captured separately, as_of from the footer.
    """
    rows = _rows(text)
    holdings: list[Holding] = []
    cash = 0.0
    as_of: date | None = None

    # locate the positions header row (the one starting with "Symbol")
    header_idx = None
    for i, row in enumerate(rows):
        if row and row[0].strip().lower() == "symbol" and any(
            "price paid" in c.lower() for c in row
        ):
            header_idx = i
            break

    if header_idx is None:
        return holdings, cash, _find_generated_date(rows)

    # column layout:
    # Symbol, Last Price, Change $, Change %, Quantity, Price Paid $,
    # Day's Gain $, Total Gain $, Total Gain %, Value $
    for row in rows[header_idx + 1:]:
        if not row or not row[0].strip():
            break  # blank line ends the positions block
        sym = row[0].strip().upper()
        if sym == "TOTAL":
            break
        if sym == "CASH":
            # cash value is the last populated numeric cell on the row
            cash = next((num(c) for c in reversed(row) if has_value(c)), 0.0)
            continue

        def col(idx: int) -> str:
            return row[idx] if idx < len(row) else ""

        holdings.append(
            Holding(
                symbol=sym,
                quantity=num(col(4)),
                avg_cost=num(col(5)),
                last_price_etrade=num(col(1)),
                etrade_total_gain=num(col(7)),
                etrade_value=num(col(9)),
                is_cusip=is_cusip(sym),
            )
        )

    return holdings, cash, _find_generated_date(rows)


def _find_generated_date(rows: list[list[str]]) -> date | None:
    """Pull the as-of date from a 'Generated at Jun 1 2026 ...' footer line."""
    for row in rows:
        if row and row[0].lower().startswith("generated at"):
            m = re.search(r"([A-Za-z]{3,9}\s+\d{1,2}\s+\d{4})", row[0])
            if m:
                return parse_date(m.group(1))
    return None


# ---------------------------------------------------------------------------
# activity parser  (DownloadTxnHistory.csv)
# ---------------------------------------------------------------------------

_OPTION_TYPES = {"bought to open", "sold to close", "option expired",
                 "sold to open", "bought to close"}


def _classify(activity_type: str, description: str, quantity: str) -> tuple[TxnType, bool]:
    """Map a broker activity label to a canonical TxnType and option flag."""
    a = activity_type.strip().lower()
    desc = description.strip().upper()
    is_opt = a in _OPTION_TYPES or desc.startswith(("PUT", "CALL"))

    if a == "bought to open":
        return TxnType.OPT_BUY, True
    if a == "sold to close":
        return TxnType.OPT_SELL, True
    if a == "option expired":
        return TxnType.OPT_EXPIRE, True
    if "dividend" in a:
        return TxnType.DIV, is_opt
    if "split" in a:
        return TxnType.SPLIT, False
    if "interest" in a:
        return TxnType.INTEREST, False
    if a in ("bought", "buy"):
        return TxnType.BUY, is_opt
    if a in ("sold", "sell"):
        return TxnType.SELL, is_opt
    return TxnType.OTHER, is_opt


def parse_activity(text: str) -> list[Transaction]:
    """Parse the account activity export into normalized Transactions.

    Stops at the first blank line / footer after the data block. Long quoted
    disclaimer paragraphs at the end are naturally excluded (they don't match
    the column count / lack a parseable date).
    """
    rows = _rows(text)
    txns: list[Transaction] = []

    header_idx = None
    cols: dict[str, int] = {}
    for i, row in enumerate(rows):
        if row and row[0].strip().lower().startswith("activity/trade date"):
            header_idx = i
            cols = {c.strip().lower(): j for j, c in enumerate(row)}
            break
    if header_idx is None:
        return txns

    def idx(*names: str) -> int:
        for n in names:
            if n in cols:
                return cols[n]
        return -1

    c_date = idx("activity/trade date")
    c_type = idx("activity type")
    c_desc = idx("description")
    c_sym = idx("symbol")
    c_qty = idx("quantity #", "quantity")
    c_price = idx("price $", "price")
    c_amt = idx("amount $", "amount")
    c_comm = idx("commission")

    for row in rows[header_idx + 1:]:
        if not row or not has_value(row[0] if row else ""):
            break  # blank line / footer
        d = parse_date(row[c_date]) if c_date >= 0 else None
        if d is None:
            break  # disclaimer text or malformed -> end of data block

        def get(i: int) -> str:
            return row[i] if 0 <= i < len(row) else ""

        sym = get(c_sym).strip().upper()
        ttype, is_opt = _classify(get(c_type), get(c_desc), get(c_qty))

        txns.append(
            Transaction(
                date=d,
                symbol=sym,
                type=ttype,
                quantity=num(get(c_qty)),
                price=num(get(c_price)),
                amount=num(get(c_amt)),
                commission=num(get(c_comm)),
                is_option=is_opt,
                description=get(c_desc).strip(),
                raw_activity_type=get(c_type).strip(),
            )
        )

    return txns


def parse_split_ratio(description: str) -> float | None:
    """Extract the split multiple from 'SPLIT RATIO  6:1' -> 6.0."""
    m = re.search(r"(\d+(?:\.\d+)?)\s*:\s*(\d+(?:\.\d+)?)", description)
    if not m:
        return None
    new, old = float(m.group(1)), float(m.group(2))
    return new / old if old else None
