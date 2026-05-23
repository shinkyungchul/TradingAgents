"""종목 검색·차트·기본정보 패널."""
from __future__ import annotations

import re
from typing import Any, Optional

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from tradingagents.dataflows.korea._common import normalize_kr_ticker
from tradingagents.dataflows.korea.price import load_ohlcv_kr
from tradingagents.dataflows.korea.dart import fetch_company_overview_raw

_PURE_NUMERIC_RE = re.compile(r"^\d{1,6}$")


def _normalize(symbol: str) -> str:
    """6자리 KRX 코드로 정규화.

    - 순수 숫자 1~6자리 → 왼쪽 0 패딩 (예: '5930' → '005930')
    - 6자리 코드 그대로 통과
    - 종목명 → normalize_kr_ticker 로 위임
    - 매핑 실패 시 ValueError
    """
    s = symbol.strip()
    if _PURE_NUMERIC_RE.match(s):
        return s.zfill(6)
    try:
        return normalize_kr_ticker(symbol)
    except ValueError:
        raise
    except Exception as exc:
        raise ValueError(f"한국 종목 코드/명을 해석할 수 없습니다: {symbol!r}") from exc


def _load_price_df(code: str, days: int = 365) -> pd.DataFrame:
    """최근 `days`일 OHLCV. load_ohlcv_kr는 (code, curr_date) 시그니처이며
    'Date' 컬럼을 가진 DataFrame을 반환 — 차트용으로 Date를 인덱스로 변환.
    """
    end = pd.Timestamp.today().strftime("%Y-%m-%d")
    try:
        df = load_ohlcv_kr(code, end)
    except Exception:
        return pd.DataFrame()
    if df.empty:
        return df
    cutoff = pd.Timestamp.today() - pd.Timedelta(days=days)
    df = df[df["Date"] >= cutoff].copy()
    df = df.set_index("Date")
    return df


def _load_overview(code: str) -> dict[str, Any]:
    try:
        return fetch_company_overview_raw(code) or {}
    except Exception:
        return {}


def load_ticker_info(symbol: str) -> dict[str, Any]:
    code = _normalize(symbol)
    df = _load_price_df(code)
    overview = _load_overview(code)
    last_close: Optional[float] = None
    if not df.empty:
        last_close = float(df["Close"].iloc[-1])
    return {
        "code": code,
        "name": overview.get("name") or overview.get("corp_name") or code,
        "market": overview.get("market") or "KOSPI",
        "marketcap": overview.get("marketcap"),
        "ceo": overview.get("ceo_nm"),
        "price_df": df,
        "last_close": last_close,
        "overview": overview,
    }


def _make_candlestick(df: pd.DataFrame, *, ticker: str) -> go.Figure:
    fig = go.Figure(
        data=[go.Candlestick(
            x=df.index, open=df["Open"], high=df["High"],
            low=df["Low"], close=df["Close"], name=ticker,
        )]
    )
    fig.update_layout(
        height=380, margin=dict(l=10, r=10, t=30, b=10),
        xaxis_rangeslider_visible=False,
    )
    return fig


def render(symbol: str) -> Optional[dict[str, Any]]:
    """종목 영역 렌더. 성공 시 ticker info dict, 실패 시 None."""
    try:
        info = load_ticker_info(symbol)
    except ValueError as e:
        st.error(f"종목을 찾을 수 없습니다: {e}")
        return None

    col_chart, col_info = st.columns([3, 2])

    with col_chart:
        if info["price_df"].empty:
            st.warning("가격 데이터를 불러오지 못했습니다.")
        else:
            st.plotly_chart(_make_candlestick(info["price_df"], ticker=info["code"]),
                            use_container_width=True)

    with col_info:
        st.subheader(f"{info['name']} · {info['code']}")
        st.caption(info["market"])
        if info["last_close"] is not None:
            st.metric("종가", f"{info['last_close']:,.0f}")
        if info["marketcap"]:
            st.write(f"**시총:** {info['marketcap']:,.0f}")
        if info["ceo"]:
            st.write(f"**대표이사:** {info['ceo']}")
        if not info["overview"]:
            st.caption("DART 기본 정보 없음 (키 미설정 또는 매핑 실패).")

    return info
