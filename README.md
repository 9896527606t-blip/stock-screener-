# Stock Screener

Near real-time stock screener for **NSE-listed Indian stocks** (Nifty 50/100/500) and **NYSE/NASDAQ US stocks** (S&P 500).

Surfaces stocks that simultaneously meet:

| Filter | Condition |
|---|---|
| P/E Ratio | < 20 |
| Volume Spike | > 2× the 20-day average |
| RSI (14) | > 50 |

Results are ranked by a composite score and displayed in a Streamlit dashboard that auto-refreshes every 60 seconds.

---

## Quick start

```bash
# 1. Install dependencies (Python 3.10+ recommended)
pip install -r requirements.txt

# 2. Run the app on port 8501
streamlit run app.py --server.port 8501
```

Then open **http://localhost:8501** in your browser.

The first scan takes 30–90 seconds depending on universe size. Subsequent refreshes hit a 55-second cache, so they're snappier.

---

## Choosing a universe

In the sidebar:

- **India · NSE** — pick Nifty 50 (~10–20 sec scan), Nifty 100 (~30 sec), or Nifty 500 (~90+ sec).
- **United States · S&P 500** — ~60–120 sec scan.

Start with **Nifty 50** to confirm everything works, then expand.

---

## Important caveats

1. **Data is delayed ~15 minutes.** This is a yfinance / Yahoo Finance limitation. "Near real-time" here means refreshed every 60 seconds, but each refresh shows 15-min-delayed quotes. For tick-level real-time, you'd need a paid API (Zerodha Kite, Upstox, Polygon).
2. **Rate limiting.** Yahoo throttles aggressive scanning. The app batches OHLCV in one HTTP call and skips the expensive P/E lookup for stocks already disqualified by RSI or volume — this keeps things well within Yahoo's tolerance for typical use.
3. **Missing data.** Many small-caps don't have a published trailing P/E. Those are excluded from results. The "scanned vs. with complete data" counter at the top shows how many were skipped.
4. **Not investment advice.** This is a screening tool. Verify everything in your broker's terminal before acting.

---

## Tweaking the filters

Edit `screener/ranker.py`:

```python
PE_MAX = 20.0          # P/E must be strictly less than this
VOL_RATIO_MIN = 2.0    # Today's volume must exceed this × 20-day avg
RSI_MIN = 50.0         # RSI(14) must be strictly greater than this
```

To change the auto-refresh interval, edit `REFRESH_SECONDS` at the top of `app.py`.

---

## Project structure

```
stock-screener/
├── CLAUDE.md              # Context for Claude Code (architecture, conventions)
├── README.md              # You are here
├── requirements.txt
├── app.py                 # Streamlit UI entry point
├── screener/
│   ├── __init__.py
│   ├── universe.py        # Ticker lists (Nifty 50/100/500, S&P 500)
│   ├── fetcher.py         # yfinance wrapper, batched download, caching
│   ├── indicators.py      # RSI(14), volume ratio
│   └── ranker.py          # Filter + composite score + sort
└── data/
    └── tickers/           # Reserved for cached ticker lists
```

---

## Troubleshooting

**Scan returns 0 results.**
Markets are flat, or filters are too strict. Try a larger universe or relax `RSI_MIN` to 45 in `screener/ranker.py`.

**`No data found, symbol may be delisted` warnings.**
Normal — some tickers in the universe lists become stale. The scanner skips them and moves on.

**App is slow / Yahoo errors.**
You're probably being rate-limited. Wait 5–10 minutes, switch to a smaller universe (Nifty 50), or run less frequently.

**Port 8501 already in use.**
Run on another port: `streamlit run app.py --server.port 8502`.
