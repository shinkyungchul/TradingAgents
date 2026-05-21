"""한국 가격·기술지표 (FinanceDataReader / pykrx)."""

import os
from datetime import datetime

import pandas as pd
import FinanceDataReader as fdr

from ._common import normalize_kr_ticker, kr_cache_path
from ..indicator_engine import BEST_IND_PARAMS, compute_indicator_window


def _load_fdr(code: str, start: str, end: str) -> pd.DataFrame:
    df = fdr.DataReader(code, start, end)
    if df is None or df.empty:
        return pd.DataFrame()
    df = df.reset_index()
    # FDR 인덱스명은 'Date' 또는 'index' — 통일
    first = df.columns[0]
    if first != "Date":
        df = df.rename(columns={first: "Date"})
    return df


def get_stock_data(symbol: str, start_date: str, end_date: str) -> str:
    datetime.strptime(start_date, "%Y-%m-%d")
    datetime.strptime(end_date, "%Y-%m-%d")
    code = normalize_kr_ticker(symbol)

    df = _load_fdr(code, start_date, end_date)
    if df.empty:
        return f"No data found for symbol '{code}' between {start_date} and {end_date}"

    for col in ("Open", "High", "Low", "Close"):
        if col in df.columns:
            df[col] = df[col].round(2)

    csv_string = df.to_csv(index=False)
    header = (
        f"# Stock data for {code} from {start_date} to {end_date}\n"
        f"# Total records: {len(df)}\n"
        f"# Data retrieved on: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n\n"
    )
    return header + csv_string


def load_ohlcv_kr(code: str, curr_date: str) -> pd.DataFrame:
    """지표 계산용 장기 OHLCV (5년), 캐시 + 룩어헤드 차단."""
    code = normalize_kr_ticker(code)
    curr_dt = pd.to_datetime(curr_date)
    today = pd.Timestamp.today()
    start_str = (today - pd.DateOffset(years=5)).strftime("%Y-%m-%d")
    end_str = today.strftime("%Y-%m-%d")
    cache = kr_cache_path(code, start_str, end_str)

    if os.path.exists(cache):
        data = pd.read_csv(cache, on_bad_lines="skip", encoding="utf-8")
    else:
        data = _load_fdr(code, start_str, end_str)
        if not data.empty:
            data.to_csv(cache, index=False, encoding="utf-8")

    if data.empty:
        return data
    data["Date"] = pd.to_datetime(data["Date"], errors="coerce")
    data = data.dropna(subset=["Date"])
    price_cols = [c for c in ["Open", "High", "Low", "Close", "Volume"] if c in data.columns]
    data[price_cols] = data[price_cols].apply(pd.to_numeric, errors="coerce")
    data = data.dropna(subset=["Close"])
    data[price_cols] = data[price_cols].ffill().bfill()
    return data[data["Date"] <= curr_dt]


def get_indicators(symbol: str, indicator: str, curr_date: str, look_back_days: int) -> str:
    if indicator not in BEST_IND_PARAMS:
        raise ValueError(
            f"Indicator {indicator} is not supported. "
            f"Please choose from: {list(BEST_IND_PARAMS.keys())}"
        )
    code = normalize_kr_ticker(symbol)
    ohlcv = load_ohlcv_kr(code, curr_date)
    if ohlcv.empty:
        return f"No indicator data found for symbol '{code}' as of {curr_date}"
    return compute_indicator_window(ohlcv, indicator, curr_date, look_back_days)
