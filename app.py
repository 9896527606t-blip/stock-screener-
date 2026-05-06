"""
Stock Screener — single-file Streamlit app.

A near real-time screener for NSE-listed Indian stocks (Nifty 50/100/500)
and NYSE/NASDAQ US stocks (S&P 500). Surfaces stocks meeting:
    - P/E ratio < 20
    - Volume spike > 2x the 20-day average
    - RSI(14) > 50

Ranks survivors by an equally-weighted composite score and auto-refreshes.

Run locally:
    pip install streamlit yfinance pandas numpy
    streamlit run app.py --server.port 8501

Or deploy to Streamlit Community Cloud — no install needed.
"""

from __future__ import annotations

import time
from datetime import datetime

import numpy as np
import pandas as pd
import streamlit as st
import yfinance as yf

# =============================================================================
# CONFIG — tweak these to change behavior
# =============================================================================
PE_MAX = 20.0          # P/E ratio must be strictly less than this
VOL_RATIO_MIN = 2.0    # Today's volume must exceed this multiple of 20-day avg
RSI_MIN = 50.0         # RSI(14) must be strictly greater than this
REFRESH_SECONDS = 60   # Auto-refresh interval
CACHE_TTL = 55         # Cache lifetime (slightly less than refresh)


# =============================================================================
# UNIVERSE — ticker lists
# =============================================================================
NIFTY_50 = [
    "RELIANCE.NS", "TCS.NS", "HDFCBANK.NS", "BHARTIARTL.NS", "ICICIBANK.NS",
    "INFY.NS", "SBIN.NS", "HINDUNILVR.NS", "ITC.NS", "LT.NS",
    "HCLTECH.NS", "BAJFINANCE.NS", "KOTAKBANK.NS", "SUNPHARMA.NS", "MARUTI.NS",
    "AXISBANK.NS", "M&M.NS", "ULTRACEMCO.NS", "NTPC.NS", "TITAN.NS",
    "ADANIENT.NS", "ASIANPAINT.NS", "BAJAJFINSV.NS", "ONGC.NS", "POWERGRID.NS",
    "WIPRO.NS", "TATAMOTORS.NS", "JSWSTEEL.NS", "COALINDIA.NS", "NESTLEIND.NS",
    "ADANIPORTS.NS", "BEL.NS", "TATASTEEL.NS", "GRASIM.NS", "TRENT.NS",
    "SBILIFE.NS", "HINDALCO.NS", "TECHM.NS", "HDFCLIFE.NS", "BAJAJ-AUTO.NS",
    "DRREDDY.NS", "CIPLA.NS", "EICHERMOT.NS", "BRITANNIA.NS", "APOLLOHOSP.NS",
    "INDUSINDBK.NS", "HEROMOTOCO.NS", "SHRIRAMFIN.NS", "TATACONSUM.NS", "LTIM.NS",
]

_NIFTY_NEXT_50 = [
    "ABB.NS", "ADANIGREEN.NS", "ADANIPOWER.NS", "ATGL.NS", "AMBUJACEM.NS",
    "DMART.NS", "BAJAJHLDNG.NS", "BANKBARODA.NS", "BERGEPAINT.NS", "BPCL.NS",
    "BOSCHLTD.NS", "CANBK.NS", "CGPOWER.NS", "CHOLAFIN.NS", "COLPAL.NS",
    "DABUR.NS", "DIVISLAB.NS", "DLF.NS", "GAIL.NS", "GODREJCP.NS",
    "HAVELLS.NS", "HAL.NS", "HDFCAMC.NS", "ICICIGI.NS", "ICICIPRULI.NS",
    "INDIGO.NS", "IOC.NS", "IRCTC.NS", "IRFC.NS", "JINDALSTEL.NS",
    "LICI.NS", "LODHA.NS", "MARICO.NS", "NAUKRI.NS", "NMDC.NS",
    "PFC.NS", "PIDILITIND.NS", "PNB.NS", "RECLTD.NS", "SHREECEM.NS",
    "SIEMENS.NS", "SRF.NS", "TATAPOWER.NS", "TORNTPHARM.NS", "TVSMOTOR.NS",
    "UNITDSPR.NS", "VBL.NS", "VEDL.NS", "ZOMATO.NS", "ZYDUSLIFE.NS",
]

NIFTY_100 = NIFTY_50 + _NIFTY_NEXT_50

_NIFTY_REMAINDER = [
    "AARTIIND.NS", "ABBOTINDIA.NS", "ABCAPITAL.NS", "ABFRL.NS", "ACC.NS",
    "ALKEM.NS", "APOLLOTYRE.NS", "ASHOKLEY.NS", "ASTRAL.NS", "AUBANK.NS",
    "AUROPHARMA.NS", "BALKRISIND.NS", "BANDHANBNK.NS", "BANKINDIA.NS",
    "BATAINDIA.NS", "BHARATFORG.NS", "BHEL.NS", "BIOCON.NS", "BLUEDART.NS",
    "BSOFT.NS", "CASTROLIND.NS", "CEATLTD.NS", "CENTRALBK.NS",
    "CESC.NS", "COFORGE.NS", "CONCOR.NS", "COROMANDEL.NS", "CRISIL.NS",
    "CROMPTON.NS", "CUB.NS", "CUMMINSIND.NS", "DALBHARAT.NS", "DEEPAKNTR.NS",
    "DELHIVERY.NS", "DIXON.NS", "EMAMILTD.NS", "ESCORTS.NS", "EXIDEIND.NS",
    "FEDERALBNK.NS", "FORTIS.NS", "GLENMARK.NS", "GMRINFRA.NS", "GODREJIND.NS",
    "GODREJPROP.NS", "GRANULES.NS", "GUJGASLTD.NS", "HINDPETRO.NS",
    "HONAUT.NS", "IDBI.NS", "IDEA.NS", "IDFCFIRSTB.NS", "IEX.NS",
    "IGL.NS", "INDHOTEL.NS", "INDIANB.NS", "INDUSTOWER.NS", "IPCALAB.NS",
    "JKCEMENT.NS", "JSWENERGY.NS", "JUBLFOOD.NS", "KAJARIACER.NS",
    "KPITTECH.NS", "LALPATHLAB.NS", "LAURUSLABS.NS", "LICHSGFIN.NS",
    "LINDEINDIA.NS", "LUPIN.NS", "M&MFIN.NS", "MAXHEALTH.NS", "MCX.NS",
    "MFSL.NS", "MGL.NS", "MOTHERSON.NS", "MPHASIS.NS", "MRF.NS",
    "MUTHOOTFIN.NS", "NATIONALUM.NS", "NAVINFLUOR.NS", "NHPC.NS", "NIACL.NS",
    "OBEROIRLTY.NS", "OFSS.NS", "OIL.NS", "PAGEIND.NS", "PERSISTENT.NS",
    "PETRONET.NS", "PHOENIXLTD.NS", "PIIND.NS", "POLICYBZR.NS",
    "POLYCAB.NS", "POONAWALLA.NS", "PRESTIGE.NS", "PVRINOX.NS",
    "RAMCOCEM.NS", "RBLBANK.NS", "SAIL.NS", "SBICARD.NS", "SOLARINDS.NS",
    "SONACOMS.NS", "STARHEALTH.NS", "SUNTV.NS", "SUPREMEIND.NS",
    "SUZLON.NS", "SYNGENE.NS", "TATACOMM.NS", "TATAELXSI.NS", "TIINDIA.NS",
    "TORNTPOWER.NS", "TRIDENT.NS", "TTML.NS", "UBL.NS",
    "UNIONBANK.NS", "UPL.NS", "VOLTAS.NS", "WHIRLPOOL.NS", "YESBANK.NS",
    "ZEEL.NS", "3MINDIA.NS", "AAVAS.NS", "AIAENG.NS",
    "AJANTPHARM.NS", "AKZOINDIA.NS", "APLAPOLLO.NS",
    "APLLTD.NS", "ASTERDM.NS", "ATUL.NS", "BAJAJELEC.NS", "BALRAMCHIN.NS",
    "BASF.NS", "BAYERCROP.NS", "BDL.NS", "BIRLACORPN.NS", "BLUESTARCO.NS",
    "BSE.NS", "CAMS.NS", "CARBORUNIV.NS", "CENTURYTEX.NS", "CERA.NS",
    "CHAMBLFERT.NS", "CHOLAHLDNG.NS", "CIEINDIA.NS", "COCHINSHIP.NS",
    "CREDITACC.NS", "CYIENT.NS", "DEEPAKFERT.NS", "DEVYANI.NS", "DRLAL.NS",
    "EIDPARRY.NS", "ELGIEQUIP.NS", "ENDURANCE.NS", "ENGINERSIN.NS",
    "EQUITASBNK.NS", "FACT.NS", "FINCABLES.NS", "FINEORG.NS", "FIVESTAR.NS",
    "FLUOROCHEM.NS", "GICRE.NS", "GILLETTE.NS", "GLAND.NS",
    "GLS.NS", "GMMPFAUDLR.NS", "GNFC.NS", "GODFRYPHLP.NS", "GPPL.NS",
    "GRINDWELL.NS", "GSPL.NS", "GUJALKALI.NS", "HATSUN.NS", "HEG.NS",
    "HFCL.NS", "HINDCOPPER.NS", "HINDZINC.NS", "HSCL.NS", "HUDCO.NS",
    "IDFC.NS", "IIFL.NS", "INDIAMART.NS", "INDIGOPNTS.NS", "INOXWIND.NS",
    "INTELLECT.NS", "IRB.NS", "ISEC.NS", "JBCHEPHARM.NS", "JKLAKSHMI.NS",
    "JKPAPER.NS", "JKTYRE.NS", "JMFINANCIL.NS", "JSL.NS", "JSWINFRA.NS",
    "JUSTDIAL.NS", "JYOTHYLAB.NS", "KALYANKJIL.NS", "KANSAINER.NS",
    "KARURVYSYA.NS", "KEC.NS", "KEI.NS", "KFINTECH.NS", "KIMS.NS",
    "KIRLOSENG.NS", "KNRCON.NS", "KSB.NS", "LATENTVIEW.NS",
    "LAXMIMACH.NS", "LEMONTREE.NS", "LTTS.NS", "MAHABANK.NS",
    "MAHSEAMLES.NS", "MANAPPURAM.NS", "MANYAVAR.NS", "MASTEK.NS", "MAZDOCK.NS",
    "MEDPLUS.NS", "METROBRAND.NS", "MINDACORP.NS", "MOIL.NS", "MOTILALOFS.NS",
    "MRPL.NS", "NATCOPHARM.NS", "NAVA.NS", "NBCC.NS", "NCC.NS",
    "NETWORK18.NS", "NLCINDIA.NS", "NUVOCO.NS", "OLECTRA.NS",
    "PEL.NS", "PFIZER.NS", "PGHH.NS", "PNBHOUSING.NS", "POLYMED.NS",
    "PPLPHARMA.NS", "PRAJIND.NS", "PRINCEPIPE.NS", "PRSMJOHNSN.NS",
    "RADICO.NS", "RAILTEL.NS", "RAINBOW.NS", "RATNAMANI.NS", "RAYMOND.NS",
    "RCF.NS", "REDINGTON.NS", "RELAXO.NS", "RHIM.NS",
    "RITES.NS", "ROUTE.NS", "RVNL.NS", "SANOFI.NS", "SAPPHIRE.NS",
    "SCHAEFFLER.NS", "SCI.NS", "SFL.NS", "SHARDAMOTR.NS", "SHILPAMED.NS",
    "SIS.NS", "SJVN.NS", "SKFINDIA.NS", "SOBHA.NS", "SONATSOFTW.NS",
    "STARCEMENT.NS", "STLTECH.NS", "SUMICHEM.NS", "SUNDARMFIN.NS",
    "SUNDRMFAST.NS", "SUNTECK.NS", "SUPRAJIT.NS", "SUVENPHAR.NS", "SWANENERGY.NS",
    "SWSOLAR.NS", "SYMPHONY.NS", "TANLA.NS", "TATACHEM.NS", "TATAINVEST.NS",
    "TEAMLEASE.NS", "THERMAX.NS", "THYROCARE.NS", "TIMKEN.NS",
    "TITAGARH.NS", "TMB.NS", "TRITURBINE.NS", "TTKPRESTIG.NS", "UCOBANK.NS",
    "UJJIVANSFB.NS", "USHAMART.NS", "UTIAMC.NS", "VAIBHAVGBL.NS", "VARROC.NS",
    "VGUARD.NS", "VIPIND.NS", "VTL.NS", "WELCORP.NS", "WELSPUNIND.NS",
    "WESTLIFE.NS", "WOCKPHARMA.NS", "ZENSARTECH.NS", "ZFCVINDIA.NS",
]

NIFTY_500 = NIFTY_100 + _NIFTY_REMAINDER

SP_500 = [
    "AAPL", "MSFT", "NVDA", "AMZN", "GOOGL", "META", "GOOG", "BRK-B", "LLY", "AVGO",
    "TSLA", "JPM", "WMT", "V", "UNH", "XOM", "MA", "PG", "JNJ", "COST",
    "HD", "ORCL", "BAC", "ABBV", "MRK", "CVX", "CRM", "KO", "AMD", "PEP",
    "ADBE", "TMO", "LIN", "MCD", "CSCO", "ACN", "WFC", "ABT", "DHR", "TXN",
    "INTU", "AMGN", "QCOM", "DIS", "GE", "VZ", "CMCSA", "PM", "IBM", "AXP",
    "CAT", "NOW", "PFE", "SPGI", "GS", "RTX", "ISRG", "T", "NEE", "UBER",
    "AMAT", "BKNG", "LOW", "SYK", "PGR", "TJX", "MS", "BLK", "HON", "MU",
    "ELV", "BSX", "VRTX", "LMT", "PLD", "C", "REGN", "MDLZ", "SCHW", "DE",
    "ETN", "ADP", "PANW", "ANET", "ADI", "BMY", "MMC", "KLAC", "GILD", "SBUX",
    "BX", "CB", "CI", "FI", "AMT", "LRCX", "UPS", "UNP", "SO", "TMUS",
    "DUK", "MO", "INTC", "ICE", "CMG", "MCK", "EQIX", "WM", "PH", "SHW",
    "ZTS", "ITW", "NKE", "PYPL", "CDNS", "AON", "GD", "CL", "MCO", "TT",
    "CSX", "USB", "PNC", "TGT", "EMR", "ECL", "WELL", "SNPS", "MMM", "APH",
    "MAR", "MSI", "FDX", "ROP", "FCX", "ORLY", "CARR", "CRWD", "NOC", "PSX",
    "HCA", "TFC", "GM", "AJG", "NSC", "AFL", "AZO", "PCAR", "SLB", "AIG",
    "PSA", "SRE", "ABNB", "DLR", "OXY", "F", "TDG", "AEP", "ROST", "VLO",
    "CPRT", "TRV", "MET", "COF", "BK", "O", "ALL", "PAYX", "GWW", "FIS",
    "URI", "SPG", "AMP", "DHI", "MNST", "ADSK", "CMI", "FAST", "MSCI", "WMB",
    "EW", "OKE", "KMB", "PCG", "CHTR", "PRU", "EXC", "DOW", "FTNT", "CTAS",
    "STZ", "BDX", "ODFL", "GIS", "CCI", "KDP", "DXCM", "KMI", "VRSK", "AME",
    "RSG", "HLT", "GEV", "MLM", "NEM", "VMC", "OTIS", "RCL", "IDXX", "IQV",
    "KR", "FANG", "HSY", "DD", "ROK", "SYY", "EA", "CTVA", "JCI", "DG",
    "MPC", "BIIB", "EOG", "GLW", "EFX", "ED", "NUE", "DVN", "XYL", "EXR",
    "WEC", "ACGL", "WTW", "DLTR", "AVB", "PEG", "ANSS", "WST", "NXPI", "MTD",
    "TSCO", "RMD", "TROW", "TEL", "FICO", "DOV", "STT", "GPN", "ON", "FTV",
    "DFS", "PPG", "CDW", "EBAY", "CHD", "BRO", "BR", "ZBH", "PPL", "FE",
    "AWK", "CNP", "CBOE", "EIX", "ETR", "CTSH", "ATO", "VICI", "DTE", "FITB",
    "STE", "PHM", "IFF", "MTB", "K", "MOH", "TRGP", "ESS", "INVH", "WAB",
    "BLDR", "CINF", "ULTA", "VTR", "EQR", "WBD", "GPC", "HPE", "RJF", "PWR",
    "VRSN", "NTAP", "DRI", "FLT", "CMS", "AEE", "HUM", "MAA", "WY", "TYL",
    "DGX", "BAX", "STX", "WAT", "AKAM", "HBAN", "BBY", "BALL", "EXPE", "OMC",
    "TXT", "RF", "DPZ", "PFG", "ARE", "VLTO", "EG", "WBA", "TER", "TDY",
    "WDC", "CFG", "IP", "NTRS", "L", "STLD", "SYF", "HRL", "LH", "JBL",
    "HOLX", "FDS", "MAS", "PNR", "AVY", "EXPD", "ALGN", "DOC", "WRB", "ZBRA",
    "BG", "NDAQ", "SWKS", "CTRA", "TXRH", "POOL", "EVRG", "CLX", "JBHT",
    "EPAM", "CAG", "MKC", "LUV", "VTRS", "DECK", "TPL", "SJM", "NVR", "AES",
    "SWK", "AMCR", "INCY", "BBWI", "UDR", "REG", "CPB", "SOLV", "JNPR", "ROL",
    "DAY", "NDSN", "GEN", "SMCI", "PODD", "JKHY", "KIM", "LYV", "CF", "NWSA",
    "FFIV", "EMN", "TFX", "TRMB", "KEY", "AOS", "CBRE", "MGM", "PNW", "DVA",
    "HSIC", "ENPH", "TAP", "CRL", "AIZ", "FOXA", "NCLH", "ALLE", "IPG", "GL",
    "WYNN", "MOS", "EL", "MHK", "FRT", "RVTY", "TECH", "CZR", "APA", "BWA",
    "IVZ", "LKQ", "MTCH", "QRVO", "PARA", "HII", "BEN", "MKTX", "CHRW", "AAL",
    "BXP", "CPT", "FMC", "BIO", "HAS", "VFC", "CCL", "RL", "ALB",
]


def get_universe(market: str, size: str = "small") -> list[str]:
    if market == "india":
        return {"small": NIFTY_50, "medium": NIFTY_100, "large": NIFTY_500}.get(size, NIFTY_50)
    if market == "us":
        return SP_500
    raise ValueError(f"Unknown market: {market!r}")


# =============================================================================
# INDICATORS — RSI, volume ratio
# =============================================================================
def rsi_wilder(close: pd.Series, period: int = 14):
    if close is None or len(close) < period + 1:
        return None
    delta = close.diff().dropna()
    if len(delta) < period:
        return None
    gains = delta.where(delta > 0, 0.0)
    losses = -delta.where(delta < 0, 0.0)
    avg_gain = gains.ewm(alpha=1 / period, adjust=False, min_periods=period).mean()
    avg_loss = losses.ewm(alpha=1 / period, adjust=False, min_periods=period).mean()
    last_gain, last_loss = avg_gain.iloc[-1], avg_loss.iloc[-1]
    if pd.isna(last_gain) or pd.isna(last_loss):
        return None
    if last_loss == 0:
        return 100.0
    return float(100 - (100 / (1 + last_gain / last_loss)))


def volume_ratio(volume: pd.Series, lookback: int = 20):
    if volume is None or len(volume) < lookback + 1:
        return None
    today = volume.iloc[-1]
    baseline = volume.iloc[-(lookback + 1):-1].mean()
    if pd.isna(today) or pd.isna(baseline) or baseline == 0:
        return None
    return float(today / baseline)


def latest_close(close: pd.Series):
    if close is None or len(close) == 0:
        return None
    val = close.iloc[-1]
    return None if pd.isna(val) else float(val)


# =============================================================================
# FETCHER — yfinance wrapper
# =============================================================================
def _download_ohlcv(tickers, period="60d"):
    if not tickers:
        return {}
    raw = yf.download(
        tickers=tickers, period=period, interval="1d",
        group_by="ticker", auto_adjust=True, progress=False, threads=True,
    )
    out = {}
    if len(tickers) == 1:
        out[tickers[0]] = raw.dropna(how="all")
        return out
    for t in tickers:
        try:
            df = raw[t].dropna(how="all")
            if not df.empty:
                out[t] = df
        except (KeyError, ValueError):
            continue
    return out


def _fetch_pe(ticker: str):
    try:
        info = yf.Ticker(ticker).info
    except Exception:
        return None
    pe = info.get("trailingPE")
    if pe is None or (isinstance(pe, float) and (pd.isna(pe) or pe <= 0)):
        return None
    try:
        return float(pe)
    except (TypeError, ValueError):
        return None


def fetch_market_data(tickers):
    ohlcv = _download_ohlcv(tickers, period="60d")
    rows = []
    for ticker in tickers:
        df = ohlcv.get(ticker)
        if df is None or df.empty or "Close" not in df.columns:
            rows.append({"ticker": ticker, "price": None, "pe": None,
                         "volume_ratio": None, "rsi": None})
            continue
        close = df["Close"]
        vol = df["Volume"] if "Volume" in df.columns else None
        price = latest_close(close)
        rsi = rsi_wilder(close, 14)
        vratio = volume_ratio(vol, 20) if vol is not None else None
        # Only fetch P/E if it might pass — saves API calls
        if (rsi is not None and rsi > RSI_MIN) and (vratio is not None and vratio > VOL_RATIO_MIN):
            pe = _fetch_pe(ticker)
        else:
            pe = None
        rows.append({"ticker": ticker, "price": price, "pe": pe,
                     "volume_ratio": vratio, "rsi": rsi})
    return pd.DataFrame(rows)


# =============================================================================
# RANKER — filter and composite score
# =============================================================================
def _minmax(s: pd.Series) -> pd.Series:
    lo, hi = s.min(), s.max()
    if pd.isna(lo) or pd.isna(hi) or hi == lo:
        return pd.Series([0.5] * len(s), index=s.index)
    return (s - lo) / (hi - lo)


def filter_and_rank(df: pd.DataFrame) -> pd.DataFrame:
    empty_extras = {
        "pe_score": pd.Series(dtype=float),
        "vol_score": pd.Series(dtype=float),
        "rsi_score": pd.Series(dtype=float),
        "composite_score": pd.Series(dtype=float),
        "rank": pd.Series(dtype=int),
    }
    if df.empty:
        return df.assign(**empty_extras)

    mask = (
        df["pe"].notna() & df["volume_ratio"].notna() & df["rsi"].notna() & df["price"].notna()
        & (df["pe"] > 0) & (df["pe"] < PE_MAX)
        & (df["volume_ratio"] > VOL_RATIO_MIN)
        & (df["rsi"] > RSI_MIN)
    )
    survivors = df.loc[mask].copy()
    if survivors.empty:
        return survivors.assign(**empty_extras)

    pe_norm = _minmax(survivors["pe"])
    vol_norm = _minmax(survivors["volume_ratio"])
    rsi_norm = _minmax(survivors["rsi"])
    survivors["pe_score"] = 1 - pe_norm
    survivors["vol_score"] = vol_norm
    survivors["rsi_score"] = rsi_norm
    survivors["composite_score"] = (survivors["pe_score"] + survivors["vol_score"] + survivors["rsi_score"]) / 3
    survivors = survivors.sort_values("composite_score", ascending=False).reset_index(drop=True)
    survivors["rank"] = survivors.index + 1
    return survivors


def stats(df_all, df_filtered):
    total = len(df_all)
    with_data = int(df_all[["pe", "volume_ratio", "rsi", "price"]].notna().all(axis=1).sum())
    return {
        "scanned": total,
        "with_complete_data": with_data,
        "passed_filters": len(df_filtered),
        "skipped": total - with_data,
    }


# =============================================================================
# STREAMLIT APP
# =============================================================================
st.set_page_config(page_title="Stock Screener", page_icon="◆", layout="wide",
                   initial_sidebar_state="expanded")

st.markdown("""
<style>
  @import url('https://fonts.googleapis.com/css2?family=Fraunces:opsz,wght@9..144,300;9..144,400;9..144,600&family=JetBrains+Mono:wght@400;500;700&display=swap');
  :root {
    --bg: #0d0e10; --bg-elev: #15171a; --border: #2a2e34;
    --text: #e8e6e1; --text-dim: #8a8a85; --text-faint: #565550;
    --accent: #d4a04a; --green: #4ea672; --rule: #33363c;
  }
  html, body, [data-testid="stAppViewContainer"] {
    background: var(--bg) !important; color: var(--text) !important;
    font-family: 'JetBrains Mono', ui-monospace, monospace;
  }
  [data-testid="stHeader"] { background: transparent; }
  [data-testid="stSidebar"] { background: var(--bg-elev) !important; border-right: 1px solid var(--border); }
  [data-testid="stSidebar"] * { color: var(--text) !important; }
  h1, h2, h3 { font-family: 'Fraunces', Georgia, serif !important; font-weight: 400; letter-spacing: -0.02em; }
  h1 { font-size: 3.2rem !important; line-height: 1 !important; font-weight: 300 !important; font-style: italic; margin-bottom: 0 !important; }
  .masthead { border-bottom: 1px solid var(--rule); padding-bottom: 1.2rem; margin-bottom: 1.6rem;
    display: flex; align-items: baseline; justify-content: space-between; gap: 2rem; flex-wrap: wrap; }
  .masthead .lede { font-size: 0.72rem; text-transform: uppercase; letter-spacing: 0.18em; color: var(--text-dim); }
  .masthead .meta { font-size: 0.72rem; text-transform: uppercase; letter-spacing: 0.14em; color: var(--text-faint); text-align: right; }
  .masthead .meta .live { color: var(--accent); font-weight: 700; }
  .masthead .meta .live::before { content: "●"; color: var(--green); margin-right: 0.4em; animation: pulse 1.6s ease-in-out infinite; }
  @keyframes pulse { 0%, 100% { opacity: 1; } 50% { opacity: 0.3; } }
  .filter-bar { display: grid; grid-template-columns: repeat(3, 1fr); gap: 1px; background: var(--border);
    border: 1px solid var(--border); margin-bottom: 1.8rem; }
  .filter-bar .cell { background: var(--bg-elev); padding: 1rem 1.2rem; }
  .filter-bar .label { font-size: 0.62rem; text-transform: uppercase; letter-spacing: 0.2em; color: var(--text-faint); margin-bottom: 0.35rem; }
  .filter-bar .value { font-family: 'Fraunces', serif; font-size: 1.7rem; font-weight: 400; line-height: 1; }
  .filter-bar .value .op { color: var(--accent); font-style: italic; }
  .stats-row { display: flex; gap: 2.5rem; margin-bottom: 1.4rem; font-size: 0.78rem; color: var(--text-dim);
    text-transform: uppercase; letter-spacing: 0.12em; }
  .stats-row strong { color: var(--accent); font-family: 'Fraunces', serif; font-style: italic; font-weight: 400;
    font-size: 1.4rem; letter-spacing: -0.01em; text-transform: none; margin-right: 0.4rem; }
  [data-testid="stDataFrame"] { border: 1px solid var(--border); background: var(--bg-elev); }
  .stSelectbox label, .stRadio label, .stCheckbox label {
    font-size: 0.7rem !important; text-transform: uppercase; letter-spacing: 0.15em; color: var(--text-dim) !important; }
  .stProgress > div > div > div { background-color: var(--accent) !important; }
  #MainMenu, footer { visibility: hidden; }
  [data-testid="stToolbar"] { display: none; }
  .empty-state { border: 1px dashed var(--border); padding: 3rem 2rem; text-align: center; color: var(--text-dim); margin-top: 1rem; }
  .empty-state .glyph { font-family: 'Fraunces', serif; font-size: 3rem; color: var(--accent); font-style: italic; margin-bottom: 0.5rem; }
  .footnote { margin-top: 2.5rem; padding-top: 1.2rem; border-top: 1px solid var(--rule);
    font-size: 0.7rem; color: var(--text-faint); letter-spacing: 0.05em; line-height: 1.7; }
</style>
""", unsafe_allow_html=True)


@st.cache_data(ttl=CACHE_TTL, show_spinner=False)
def cached_fetch(tickers_tuple):
    return fetch_market_data(list(tickers_tuple))


# Sidebar
with st.sidebar:
    st.markdown("### Configuration")
    st.markdown("---")
    market = st.radio("Market", options=["india", "us"],
                      format_func=lambda x: {"india": "India  ·  NSE", "us": "United States  ·  S&P 500"}[x], index=0)
    if market == "india":
        size = st.selectbox("Universe", options=["small", "medium", "large"],
                            format_func=lambda x: {"small": "Nifty 50  ·  fastest", "medium": "Nifty 100", "large": "Nifty 500  ·  slowest"}[x], index=0)
    else:
        size = "small"
        st.caption("S&P 500 (≈500 tickers)")
    st.markdown("---")
    auto_refresh = st.checkbox("Auto-refresh every 60s", value=True)
    if st.button("Scan now", type="primary", use_container_width=True):
        cached_fetch.clear()
        st.rerun()
    st.markdown("---")
    st.caption("Data: Yahoo Finance via yfinance. Quotes are delayed ~15 min. Not investment advice.")

# Masthead
now_str = datetime.now().strftime("%a %d %b %Y  ·  %H:%M:%S")
universe_label = {("india", "small"): "Nifty 50", ("india", "medium"): "Nifty 100",
                  ("india", "large"): "Nifty 500", ("us", "small"): "S&P 500"}[(market, size)]

st.markdown(f"""
<div class="masthead">
  <div>
    <div class="lede">Vol. 01 · A momentum & value screener</div>
    <h1>The Edge</h1>
  </div>
  <div class="meta">
    <div class="live">Live · {universe_label}</div>
    <div>{now_str}</div>
  </div>
</div>
""", unsafe_allow_html=True)

# Filter bar
st.markdown(f"""
<div class="filter-bar">
  <div class="cell"><div class="label">P / E Ratio</div><div class="value"><span class="op">&lt;</span> {PE_MAX:.0f}</div></div>
  <div class="cell"><div class="label">Volume Spike</div><div class="value"><span class="op">&gt;</span> {VOL_RATIO_MIN:.0f}× <span style="font-size: 0.9rem; color: var(--text-faint);">(20d avg)</span></div></div>
  <div class="cell"><div class="label">RSI (14)</div><div class="value"><span class="op">&gt;</span> {RSI_MIN:.0f}</div></div>
</div>
""", unsafe_allow_html=True)

# Scan
tickers = get_universe(market, size)
with st.spinner(f"Scanning {len(tickers)} tickers — this can take 30–90 seconds…"):
    df_all = cached_fetch(tuple(tickers))

df_ranked = filter_and_rank(df_all)
s = stats(df_all, df_ranked)

st.markdown(f"""
<div class="stats-row">
  <div><strong>{s['scanned']}</strong>scanned</div>
  <div><strong>{s['with_complete_data']}</strong>with complete data</div>
  <div><strong>{s['passed_filters']}</strong>passed all 3 filters</div>
</div>
""", unsafe_allow_html=True)

if df_ranked.empty:
    st.markdown("""
    <div class="empty-state">
      <div class="glyph">∅</div>
      <div>No stocks pass all three filters right now.</div>
      <div style="margin-top: 0.5rem; font-size: 0.75rem;">Try a larger universe, or wait for the next refresh.</div>
    </div>
    """, unsafe_allow_html=True)
else:
    display = df_ranked[["rank", "ticker", "price", "pe", "volume_ratio", "rsi", "composite_score"]].copy()
    display.columns = ["#", "Ticker", "Price", "P/E", "Vol Ratio", "RSI", "Score"]
    st.dataframe(display, hide_index=True, use_container_width=True,
                 height=min(60 + 35 * len(display), 700),
                 column_config={
                     "#": st.column_config.NumberColumn(format="%d", width="small"),
                     "Ticker": st.column_config.TextColumn(width="medium"),
                     "Price": st.column_config.NumberColumn(format="%.2f"),
                     "P/E": st.column_config.NumberColumn(format="%.2f"),
                     "Vol Ratio": st.column_config.NumberColumn(format="%.2fx"),
                     "RSI": st.column_config.NumberColumn(format="%.1f"),
                     "Score": st.column_config.ProgressColumn(format="%.3f", min_value=0.0, max_value=1.0),
                 })

st.markdown(f"""
<div class="footnote">
  Composite score = mean of three normalized signals (lower P/E, higher volume ratio, higher RSI),
  ranked across stocks that pass all filters. Normalization is min-max within the current scan.
  <br>
  Auto-refresh: {'ON · every 60s' if auto_refresh else 'OFF'} ·
  Cache TTL: {CACHE_TTL}s ·
  Data delayed ~15 min by source.
</div>
""", unsafe_allow_html=True)

if auto_refresh:
    time.sleep(REFRESH_SECONDS)
    st.rerun()
