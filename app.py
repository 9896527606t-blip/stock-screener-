"""
Stock Screener — Streamlit UI.

Run with:
    streamlit run app.py --server.port 8501
"""

from __future__ import annotations

import time
from datetime import datetime

import pandas as pd
import streamlit as st

from screener.fetcher import fetch_market_data
from screener.ranker import PE_MAX, RSI_MIN, VOL_RATIO_MIN, filter_and_rank, stats
from screener.universe import get_universe

# -------------------------------------------------------------------- config
REFRESH_SECONDS = 60
CACHE_TTL = 55  # slightly less than refresh interval so each refresh hits fresh data

st.set_page_config(
    page_title="Stock Screener",
    page_icon="◆",
    layout="wide",
    initial_sidebar_state="expanded",
)

# -------------------------------------------------------------------- styling
st.markdown(
    """
    <style>
      @import url('https://fonts.googleapis.com/css2?family=Fraunces:opsz,wght@9..144,300;9..144,400;9..144,600;9..144,800&family=JetBrains+Mono:wght@400;500;700&display=swap');

      :root {
        --bg: #0d0e10;
        --bg-elev: #15171a;
        --bg-elev-2: #1c1f23;
        --border: #2a2e34;
        --text: #e8e6e1;
        --text-dim: #8a8a85;
        --text-faint: #565550;
        --accent: #d4a04a;          /* amber */
        --accent-dim: #8a6730;
        --green: #4ea672;
        --red: #c4554a;
        --rule: #33363c;
      }

      html, body, [data-testid="stAppViewContainer"] {
        background: var(--bg) !important;
        color: var(--text) !important;
        font-family: 'JetBrains Mono', ui-monospace, monospace;
      }

      [data-testid="stHeader"] { background: transparent; }
      [data-testid="stSidebar"] {
        background: var(--bg-elev) !important;
        border-right: 1px solid var(--border);
      }
      [data-testid="stSidebar"] * { color: var(--text) !important; }

      h1, h2, h3, .display {
        font-family: 'Fraunces', Georgia, serif !important;
        font-weight: 400;
        letter-spacing: -0.02em;
      }

      h1 {
        font-size: 3.2rem !important;
        line-height: 1 !important;
        font-weight: 300 !important;
        font-style: italic;
        color: var(--text);
        margin-bottom: 0 !important;
      }

      .masthead {
        border-bottom: 1px solid var(--rule);
        padding-bottom: 1.2rem;
        margin-bottom: 1.6rem;
        display: flex;
        align-items: baseline;
        justify-content: space-between;
        gap: 2rem;
        flex-wrap: wrap;
      }
      .masthead .lede {
        font-family: 'JetBrains Mono', monospace;
        font-size: 0.72rem;
        text-transform: uppercase;
        letter-spacing: 0.18em;
        color: var(--text-dim);
      }
      .masthead .meta {
        font-family: 'JetBrains Mono', monospace;
        font-size: 0.72rem;
        text-transform: uppercase;
        letter-spacing: 0.14em;
        color: var(--text-faint);
        text-align: right;
      }
      .masthead .meta .live {
        color: var(--accent);
        font-weight: 700;
      }
      .masthead .meta .live::before {
        content: "●";
        color: var(--green);
        margin-right: 0.4em;
        animation: pulse 1.6s ease-in-out infinite;
      }
      @keyframes pulse {
        0%, 100% { opacity: 1; }
        50% { opacity: 0.3; }
      }

      .filter-bar {
        display: grid;
        grid-template-columns: repeat(3, 1fr);
        gap: 1px;
        background: var(--border);
        border: 1px solid var(--border);
        margin-bottom: 1.8rem;
      }
      .filter-bar .cell {
        background: var(--bg-elev);
        padding: 1rem 1.2rem;
      }
      .filter-bar .label {
        font-size: 0.62rem;
        text-transform: uppercase;
        letter-spacing: 0.2em;
        color: var(--text-faint);
        margin-bottom: 0.35rem;
      }
      .filter-bar .value {
        font-family: 'Fraunces', serif;
        font-size: 1.7rem;
        font-weight: 400;
        color: var(--text);
        line-height: 1;
      }
      .filter-bar .value .op { color: var(--accent); font-style: italic; }

      .stats-row {
        display: flex;
        gap: 2.5rem;
        margin-bottom: 1.4rem;
        font-size: 0.78rem;
        color: var(--text-dim);
        text-transform: uppercase;
        letter-spacing: 0.12em;
      }
      .stats-row strong {
        color: var(--accent);
        font-family: 'Fraunces', serif;
        font-style: italic;
        font-weight: 400;
        font-size: 1.4rem;
        letter-spacing: -0.01em;
        text-transform: none;
        margin-right: 0.4rem;
      }

      [data-testid="stDataFrame"] {
        border: 1px solid var(--border);
        background: var(--bg-elev);
      }

      /* selectbox & buttons */
      .stSelectbox label, .stRadio label, .stCheckbox label {
        font-size: 0.7rem !important;
        text-transform: uppercase;
        letter-spacing: 0.15em;
        color: var(--text-dim) !important;
      }

      /* progress bar */
      .stProgress > div > div > div { background-color: var(--accent) !important; }

      /* hide Streamlit default chrome */
      #MainMenu, footer { visibility: hidden; }
      [data-testid="stToolbar"] { display: none; }

      .empty-state {
        border: 1px dashed var(--border);
        padding: 3rem 2rem;
        text-align: center;
        color: var(--text-dim);
        margin-top: 1rem;
      }
      .empty-state .glyph {
        font-family: 'Fraunces', serif;
        font-size: 3rem;
        color: var(--accent-dim);
        font-style: italic;
        margin-bottom: 0.5rem;
      }

      .footnote {
        margin-top: 2.5rem;
        padding-top: 1.2rem;
        border-top: 1px solid var(--rule);
        font-size: 0.7rem;
        color: var(--text-faint);
        letter-spacing: 0.05em;
        line-height: 1.7;
      }
    </style>
    """,
    unsafe_allow_html=True,
)

# ---------------------------------------------------------------- cached fetch
@st.cache_data(ttl=CACHE_TTL, show_spinner=False)
def cached_fetch(tickers_tuple: tuple[str, ...]) -> pd.DataFrame:
    """Cached wrapper around fetch_market_data. Tuple input so it's hashable."""
    return fetch_market_data(list(tickers_tuple))


# ----------------------------------------------------------------- sidebar
with st.sidebar:
    st.markdown("### Configuration")
    st.markdown("---")

    market = st.radio(
        "Market",
        options=["india", "us"],
        format_func=lambda x: {"india": "India  ·  NSE", "us": "United States  ·  S&P 500"}[x],
        index=0,
    )

    if market == "india":
        size = st.selectbox(
            "Universe",
            options=["small", "medium", "large"],
            format_func=lambda x: {
                "small": "Nifty 50  ·  fastest",
                "medium": "Nifty 100",
                "large": "Nifty 500  ·  slowest",
            }[x],
            index=0,
        )
    else:
        size = "small"
        st.caption("S&P 500 (≈500 tickers)")

    st.markdown("---")
    auto_refresh = st.checkbox("Auto-refresh every 60s", value=True)

    if st.button("Scan now", type="primary", use_container_width=True):
        cached_fetch.clear()
        st.rerun()

    st.markdown("---")
    st.caption(
        "Data: Yahoo Finance via yfinance. "
        "Quotes are delayed ~15 min. "
        "Not investment advice."
    )

# ----------------------------------------------------------------- masthead
now = datetime.now().strftime("%a %d %b %Y  ·  %H:%M:%S")
universe_label = {
    ("india", "small"): "Nifty 50",
    ("india", "medium"): "Nifty 100",
    ("india", "large"): "Nifty 500",
    ("us", "small"): "S&P 500",
}[(market, size)]

st.markdown(
    f"""
    <div class="masthead">
      <div>
        <div class="lede">Vol. 01 · A momentum & value screener</div>
        <h1>The Edge</h1>
      </div>
      <div class="meta">
        <div class="live">Live · {universe_label}</div>
        <div>{now}</div>
      </div>
    </div>
    """,
    unsafe_allow_html=True,
)

# ----------------------------------------------------------------- filter bar
st.markdown(
    f"""
    <div class="filter-bar">
      <div class="cell">
        <div class="label">P / E Ratio</div>
        <div class="value"><span class="op">&lt;</span> {PE_MAX:.0f}</div>
      </div>
      <div class="cell">
        <div class="label">Volume Spike</div>
        <div class="value"><span class="op">&gt;</span> {VOL_RATIO_MIN:.0f}× <span style="font-size: 0.9rem; color: var(--text-faint);">(20d avg)</span></div>
      </div>
      <div class="cell">
        <div class="label">RSI (14)</div>
        <div class="value"><span class="op">&gt;</span> {RSI_MIN:.0f}</div>
      </div>
    </div>
    """,
    unsafe_allow_html=True,
)

# ----------------------------------------------------------------- scan
tickers = get_universe(market, size)

with st.spinner(f"Scanning {len(tickers)} tickers — this can take 30–90 seconds…"):
    df_all = cached_fetch(tuple(tickers))

df_ranked = filter_and_rank(df_all)
s = stats(df_all, df_ranked)

# ----------------------------------------------------------------- stats row
st.markdown(
    f"""
    <div class="stats-row">
      <div><strong>{s['scanned']}</strong>scanned</div>
      <div><strong>{s['with_complete_data']}</strong>with complete data</div>
      <div><strong>{s['passed_filters']}</strong>passed all 3 filters</div>
    </div>
    """,
    unsafe_allow_html=True,
)

# ----------------------------------------------------------------- table
if df_ranked.empty:
    st.markdown(
        """
        <div class="empty-state">
          <div class="glyph">∅</div>
          <div>No stocks pass all three filters right now.</div>
          <div style="margin-top: 0.5rem; font-size: 0.75rem;">Try a larger universe, or wait for the next refresh.</div>
        </div>
        """,
        unsafe_allow_html=True,
    )
else:
    display = df_ranked[
        ["rank", "ticker", "price", "pe", "volume_ratio", "rsi", "composite_score"]
    ].copy()
    display.columns = ["#", "Ticker", "Price", "P/E", "Vol Ratio", "RSI", "Score"]

    st.dataframe(
        display,
        hide_index=True,
        use_container_width=True,
        height=min(60 + 35 * len(display), 700),
        column_config={
            "#": st.column_config.NumberColumn(format="%d", width="small"),
            "Ticker": st.column_config.TextColumn(width="medium"),
            "Price": st.column_config.NumberColumn(format="%.2f"),
            "P/E": st.column_config.NumberColumn(format="%.2f"),
            "Vol Ratio": st.column_config.NumberColumn(format="%.2fx"),
            "RSI": st.column_config.NumberColumn(format="%.1f"),
            "Score": st.column_config.ProgressColumn(
                format="%.3f",
                min_value=0.0,
                max_value=1.0,
            ),
        },
    )

# ----------------------------------------------------------------- footnote
st.markdown(
    f"""
    <div class="footnote">
      Composite score = mean of three normalized signals (lower P/E, higher volume ratio, higher RSI),
      ranked across stocks that pass all filters. Normalization is min-max within the current scan.
      <br>
      Auto-refresh: {'ON · every 60s' if auto_refresh else 'OFF'} ·
      Cache TTL: {CACHE_TTL}s ·
      Data delayed ~15 min by source.
    </div>
    """,
    unsafe_allow_html=True,
)

# ----------------------------------------------------------------- auto-refresh
if auto_refresh:
    time.sleep(REFRESH_SECONDS)
    st.rerun()
