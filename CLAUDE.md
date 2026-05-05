# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

A near real-time stock screener that fetches data from Yahoo Finance via the `yfinance` library and surfaces stocks meeting all three of these criteria simultaneously:

1. **P/E ratio < 20** (value filter)
2. **Volume spike > 2× the 20-day average volume** (momentum/interest filter)
3. **RSI(14) > 50** (bullish trend filter)

Results are ranked by a composite score combining all three signals and rendered in a Streamlit UI that auto-refreshes every 60 seconds.

The user can choose between two universes at runtime:
- **Indian NSE-listed**: Nifty 50 / Nifty 100 / Nifty 500
- **US NYSE-listed**: S&P 500 (used as the practical large-cap NYSE/NASDAQ universe — yfinance has no clean "all NYSE" list)

## Architecture

```
stock-screener/
├── CLAUDE.md              # This file — context for Claude
├── README.md              # User-facing setup/run instructions
├── requirements.txt       # Python deps
├── app.py                 # Streamlit entry point — UI + auto-refresh
├── screener/
│   ├── __init__.py
│   ├── universe.py        # Ticker lists for Nifty 50/100/500 + S&P 500
│   ├── fetcher.py         # yfinance wrapper with caching + retries + batching
│   ├── indicators.py      # RSI(14), volume ratio, P/E filter logic
│   └── ranker.py          # Composite scoring + ranking
└── data/
    └── tickers/           # Cached ticker lists (auto-populated)
```

### Module responsibilities

- **`universe.py`** — pure data; returns lists of yfinance-compatible ticker symbols. Indian tickers use the `.NS` suffix.
- **`fetcher.py`** — handles all yfinance interaction. Uses `yf.download()` in batches for efficiency, falls back to per-ticker `Ticker.info` for fundamentals (P/E). Implements `@st.cache_data` with TTL so the UI's auto-refresh doesn't hammer Yahoo.
- **`indicators.py`** — stateless math. RSI uses Wilder's smoothing (14-period). Volume ratio = today's volume / 20-day SMA of volume.
- **`ranker.py`** — applies the three filters AND together, then computes a composite score:
  - Each metric is normalized to a 0–1 range across the filtered set
  - For P/E: lower is better → score = 1 - normalized
  - For volume_ratio: higher is better → score = normalized
  - For RSI: higher is better (within filtered range >50) → score = normalized
  - Final = simple average of the three. Equal weights.
- **`app.py`** — Streamlit page. Sidebar controls (market, universe size, refresh toggle). Main area shows last-updated timestamp, scan progress, and the ranked DataFrame. Uses `st.autorefresh` via a manual rerun + `time.sleep` pattern, since `streamlit-autorefresh` is a separate package; we keep deps minimal.

## Important Constraints & Caveats

### Data freshness
- yfinance data is **delayed ~15 minutes** for both Indian and US markets. This is NOT a tick-level real-time feed.
- "Near real-time" in this project = **60-second refresh of delayed quotes**. For true real-time, swap `fetcher.py` to use a paid API (Zerodha Kite, Upstox, Polygon).

### Rate limiting
- Yahoo throttles aggressive scanning. Scanning 500 tickers individually triggers throttling fast.
- We mitigate by:
  1. Using `yf.download(tickers=[...], period="60d")` which batches OHLCV in one HTTP call.
  2. Caching `Ticker.info` results (where P/E lives) with a 5-minute TTL — P/E doesn't change minute-to-minute anyway.
  3. Defaulting the universe to **Nifty 50** so first-run experience is fast (~10–20 sec). Users opt into Nifty 500 explicitly.

### Missing/bad data
- Many small-caps have `None` for `trailingPE`. These are **excluded** (cannot pass the P/E filter without a value).
- If yfinance returns empty data for a ticker, the scanner skips it silently and counts it in a "skipped" tally shown in the UI.

## Running locally

```bash
pip install -r requirements.txt
streamlit run app.py --server.port 8501
```

UI opens at `http://localhost:8501`.

## Common modifications

- **Change filter thresholds** → edit the constants at the top of `screener/ranker.py` (`PE_MAX`, `VOL_RATIO_MIN`, `RSI_MIN`).
- **Change refresh interval** → edit `REFRESH_SECONDS` in `app.py`.
- **Add a new universe (e.g., Nasdaq 100)** → add a new function to `screener/universe.py` returning the ticker list, then wire it into the sidebar selectbox in `app.py`.
- **Change ranking weights** → edit `composite_score()` in `screener/ranker.py`. Currently equal-weighted average.
- **Switch to a paid real-time API** → replace `fetcher.fetch_market_data()`. Keep its return signature (a DataFrame with columns: ticker, price, pe, volume_ratio, rsi) so the rest of the pipeline is unaffected.

## Testing notes

There are no formal tests. Sanity-check by:
1. Run with a tiny universe (Nifty 50) and confirm the table populates within ~30 sec.
2. Verify a known stock's RSI matches what TradingView shows (allow small differences — yfinance uses adjusted close).
3. Confirm filters are AND'd, not OR'd: a stock with P/E=15 but RSI=40 should NOT appear.
