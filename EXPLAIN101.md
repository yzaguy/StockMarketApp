# 📘 Explain101 — The Portfolio Analyzer in Plain English

This document explains the whole project with as little jargon as possible.
No prior coding knowledge assumed. If you ever wonder *"what is this folder
for?"* or *"what does Pandas actually do?"* — this is your map.

---

## 1. The big picture (the restaurant analogy)

Think of this app like a **restaurant**:

- **You** walk in with raw ingredients — your two CSV files from E\*TRADE.
- The **kitchen** (a set of Python files) cleans, chops, and cooks those
  ingredients into finished dishes — tables, charts, and numbers.
- The **dining room** (the screen you see in your browser) plates everything
  nicely so you can enjoy it across three "tables" (the three tabs).

Your job is just to hand over the ingredients. Everything else happens behind
the scenes.

---

## 2. What problem does it solve?

You had two spreadsheets:

1. **A snapshot** — "here's what I own *right now*" (quantities and what you
   paid on average).
2. **A transaction history** — "here's everything that happened since the start
   of 2025" (dividends, a stock split, some options trades). Because I dont have any data priot to 2025.

On their own, each is just a wall of numbers. The app **combines them**, looks
up **today's real market prices** from the internet, and answers questions like:

- What is my portfolio worth today?
- How is it split across my different stocks? (a pie chart)
- Am I up or down on each holding?
- What's my annualized return? (the "XIRR" number)
- How has my total value moved over time? (a trend line)

---

## 3. The tools we used (and what each one is *for*)

Imagine building a house. You need different tools for different jobs. Here are
ours:

### 🟦 Streamlit — "the dining room / the app's face"
Streamlit is what turns plain Python into a **website you can click around in**,
without us having to build a website from scratch. Every button, tab, file
uploader, chart, and metric card you see on screen is Streamlit doing its thing.
One line of code like "show a metric card" becomes a polished box on screen.

> **In one sentence:** Streamlit is the magic that makes our calculations show
> up as a clickable app in your browser.

### 🟩 UV — "the supplies manager"
A Python app depends on lots of pre-built toolkits (called "packages") written
by other people. UV is the assistant that **fetches and organizes** exactly the
right versions of those toolkits, and keeps them in a private box for this
project so they don't clash with anything else on your computer. When you run
`uv run streamlit run app.py`, UV makes sure every tool is present before
starting.

> **In one sentence:** UV installs and manages all the building blocks the app
> needs, cleanly and reproducibly.

### 🟨 Pandas — "the master spreadsheet engine"
Pandas is like **Excel living inside the code**. It holds data in tables (rows
and columns), and it's brilliant at slicing, summing, sorting, and combining
them. When we calculate "total cost basis" or "value over time," Pandas is
doing the heavy spreadsheet math instantly.

> **In one sentence:** Pandas is the super-powered spreadsheet that does all the
> number-crunching.

### 🟧 yfinance — "the price-checker that calls the stock market"
We need today's price (and past prices) for each stock. yfinance is a free tool
that **looks those up from Yahoo Finance** over the internet. Hand it a ticker
like `JNJ`, and it tells us the latest price and the daily history.

> **In one sentence:** yfinance fetches live and historical stock prices off the
> internet.

### 🟥 pyxirr — "the return calculator"
XIRR is a specific, fiddly financial calculation (your annualized rate of return
when money goes in and out at different times). Doing it by hand is painful;
pyxirr does it accurately in an instant.

> **In one sentence:** pyxirr computes the annualized return number for us.

### 🟪 Plotly — "the chart artist"
Plotly draws the **interactive pie chart** (allocation) and the **trend line**
(value over time). You can hover over them and they respond.

> **In one sentence:** Plotly turns numbers into the pretty, interactive charts.

---

## 4. The folders and files (a guided tour)

Here's the project laid out, with a plain-English purpose for each. The
indentation shows what lives inside what.

```
StockMarketApp/                 ← the whole project lives in this one folder
│
├── app.py                      ← THE FRONT DESK. The screen you interact with.
│
├── src/                        ← THE KITCHEN. All the behind-the-scenes "cooks".
│   ├── models.py               ← the standard forms/templates for our data
│   ├── parsers.py              ← reads & cleans your messy CSV files
│   ├── prices.py               ← phones the stock market for prices (yfinance)
│   ├── reconstruct.py          ← rebuilds your share counts over time
│   ├── portfolio.py            ← does the "what do I own & am I up/down" math
│   └── performance.py          ← does the returns, XIRR, and trend-line math
│
├── README.md                   ← short setup/run instructions (for developers)
├── EXPLAIN101.md               ← this friendly document
│
├── pyproject.toml              ← the project's shopping list of tools needed
├── uv.lock                     ← the exact receipt of tool versions installed
│
├── .gitignore                  ← a "do not save these" list for version control
├── .streamlit/config.toml      ← look-and-feel settings (colors, theme)
│
└── .venv/                      ← the private box of installed tools (auto-made)
```

### The two "areas" explained

**`app.py` — the front desk (the dining room).**
This is the only file that knows about *what you see*. It lays out the three
tabs, the upload button, the tables, the metric cards, and the charts. It does
almost no math itself — instead it asks the "kitchen" (the `src` folder) to do
the work and then displays the results.

**`src/` — the kitchen (the cooks).**
Each file here has one clear job, like a station in a kitchen:

| File | Plain-English job |
|---|---|
| `models.py` | Defines the **standard forms** we record data on — e.g. "a Transaction always has a date, a symbol, a quantity…". Like blank templates everyone agrees to fill in the same way. |
| `parsers.py` | The **translator**. Your broker's CSVs are messy (extra header rows, footnotes, odd number formats). This file reads them and turns them into the clean standard forms. |
| `prices.py` | The **price-checker**. Calls yfinance to get current and past prices, remembers recent answers so it doesn't ask twice, and falls back to the broker's last price if a stock can't be found. |
| `reconstruct.py` | The **time-machine**. Figures out how many shares you held *in the past*, carefully accounting for the stock split and reinvested dividends. |
| `portfolio.py` | The **accountant for today**. Builds the holdings table and works out value, weight, and whether you're up or down on each position. |
| `performance.py` | The **performance analyst**. Calculates lifetime totals, the XIRR return number, and the value-over-time trend line. |

### The "settings & bookkeeping" files

- **`pyproject.toml`** — the **shopping list**: it names the tools the project
  needs (Streamlit, Pandas, etc.). Human-readable.
- **`uv.lock`** — the **detailed receipt**: it records the *exact* version of
  every tool that got installed, so the app behaves identically on any machine.
  You never edit this by hand; UV maintains it.
- **`.gitignore`** — a **"don't save this" list**. It tells version control to
  skip your private CSVs, the big `.venv` box, and temporary logs.
- **`.streamlit/config.toml`** — **decoration settings**: the accent color,
  light theme, and font.
- **`.venv/`** — the **private supply box** UV fills with the installed tools.
  It's large and machine-specific, so it's never saved to version control (it
  can always be rebuilt from the shopping list + receipt).

---

## 5. How a single click flows through the app

Let's trace what happens when you upload your files and look at the Performance
tab. Follow the numbered path:

```
   YOU                app.py            src/ (the kitchen)         internet
    │                   │                       │                     │
1.  │ upload 2 CSVs ───►│                       │                     │
    │                   │ 2. "translate these"  │                     │
    │                   ├──────────────────────►│ parsers.py cleans   │
    │                   │                        │   them into tables  │
    │                   │ 3. "what are they worth?"                    │
    │                   ├──────────────────────►│ prices.py asks ────►│ Yahoo
    │                   │                        │              prices │ Finance
    │                   │                        │◄─────────────────── │
    │                   │ 4. "do the math"       │ reconstruct +       │
    │                   ├──────────────────────►│ portfolio +         │
    │                   │                        │ performance compute │
    │                   │◄───────────────────────  finished numbers   │
5.  │◄── tables, charts │  Streamlit plates them                       │
    │    & metric cards │  onto your screen                            │
```

1. **You** drop in the two CSV files and click *Process*.
2. **app.py** hands them to **parsers.py**, which cleans the mess into tidy
   tables.
3. **app.py** asks **prices.py** for prices; prices.py calls **Yahoo Finance**
   over the internet and brings the numbers back.
4. **app.py** asks the math files (**reconstruct → portfolio → performance**) to
   crunch everything — quantities over time, today's value, returns, XIRR.
5. **Streamlit** takes those finished results and *plates* them as the tables,
   the pie chart, the trend line, and the metric cards you see.

The key idea: **app.py coordinates, the `src` files do the real work, and
Streamlit handles the visuals.** Each part has one job, which keeps things tidy
and easy to fix.

---

## 6. The three tabs, in plain terms

1. **📥 Transactions** — Where you bring your ingredients in. Upload the CSVs or
   type entries by hand. Shows your full activity list.
2. **💼 Portfolio** — Your "what I own today" dashboard: a table of each holding
   with how much it's worth and whether you're up or down, plus a pie chart of
   how your money is split.
3. **📊 Performance** — Your "how am I doing overall" dashboard: big-number
   cards (total invested, current value, returns, XIRR) and a line showing how
   your total value moved over time.

---

## 7. A few honest caveats (so the numbers make sense)

- **"Since Jan 2025" labels.** Your transaction file only goes back to the start
  of 2025, and it doesn't contain when you *originally* bought your older
  stocks. So the time-based numbers (XIRR and the trend line) are measured from
  Jan 2025 onward — clearly labeled — rather than from the very beginning.
- **Prices come from the internet.** If Yahoo Finance doesn't have a stock
  (e.g. a delisted/worthless one), the app falls back to the last price your
  broker reported and flags it.
- **Data isn't saved between sessions (yet).** If you close and reopen the app,
  you re-upload your files. Saving them permanently is an easy future upgrade.

---

## 8. Glossary (one-liners)

- **CSV** — a plain spreadsheet file (comma-separated values).
- **Package / library** — a pre-built toolkit of code someone else wrote.
- **Ticker / symbol** — a stock's short code (e.g. `JNJ` for Johnson & Johnson).
- **Cost basis** — the total amount you paid for what you currently hold.
- **Unrealized P&L** — paper profit/loss on things you still own (not yet sold).
- **DRIP** — Dividend Reinvestment: dividends automatically buy more shares.
- **Stock split** — a company multiplies its share count (price drops to match);
  your total value doesn't change, just the share count and per-share price.
- **XIRR** — your annualized rate of return, accounting for the timing of money
  in and out.
- **Allocation** — how your total money is divided across holdings.

---

*That's the whole thing. You hand over two files; a small team of specialized
"cooks" cleans them, looks up prices, does the math; and Streamlit serves it all
up as a friendly dashboard.*
