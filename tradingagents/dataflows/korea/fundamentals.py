"""한국 재무·공시. DART 우선, 키 없으면 FDR 폴백 + 정보성 메시지."""

from datetime import datetime

import FinanceDataReader as fdr

from ._common import normalize_kr_ticker
from . import dart

_NO_KEY = (
    "DART API 키 미설정 — {what} 제한. opendart.fss.or.kr 에서 무료 키 발급 후 "
    "환경변수 DART_API_KEY 설정 시 정식 데이터가 제공됩니다."
)


def _fdr_snapshot(code: str) -> dict:
    """FDR 상장사 스냅샷에서 PER/PBR/시총 등 추출."""
    listing = fdr.StockListing("KRX")
    row = listing.loc[listing["Code"] == code]
    if row.empty:
        return {}
    r = row.iloc[0].to_dict()
    return {k: r[k] for k in ("Name", "Market", "Marcap", "Stocks") if k in r}


def get_fundamentals(ticker: str, curr_date: str = None) -> str:
    code = normalize_kr_ticker(ticker)
    overview = dart.fetch_company_overview(code)
    header = (
        f"# Company Fundamentals for {code}\n"
        f"# Data retrieved on: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n\n"
    )
    if overview:
        return header + overview
    snap = _fdr_snapshot(code)
    if not snap:
        return header + _NO_KEY.format(what="재무 개요")
    body = "\n".join(f"{k}: {v}" for k, v in snap.items())
    return header + _NO_KEY.format(what="상세 재무") + "\n\n" + body


def _statement(code: str, freq: str, curr_date: str, label: str) -> str:
    code = normalize_kr_ticker(code)
    out = dart.fetch_financial_statement(code, freq, curr_date or datetime.now().strftime("%Y-%m-%d"))
    header = (
        f"# {label} for {code} ({freq})\n"
        f"# Data retrieved on: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n\n"
    )
    if out:
        return header + out
    return header + _NO_KEY.format(what=label)


def get_balance_sheet(ticker: str, freq: str = "quarterly", curr_date: str = None) -> str:
    return _statement(ticker, freq, curr_date, "Balance Sheet")


def get_cashflow(ticker: str, freq: str = "quarterly", curr_date: str = None) -> str:
    return _statement(ticker, freq, curr_date, "Cash Flow")


def get_income_statement(ticker: str, freq: str = "quarterly", curr_date: str = None) -> str:
    return _statement(ticker, freq, curr_date, "Income Statement")


def get_insider_transactions(ticker: str) -> str:
    code = normalize_kr_ticker(ticker)
    out = dart.fetch_insider(code)
    header = f"# Insider Transactions for {code}\n\n"
    if out:
        return header + out
    return header + "DART API 키 미설정 — 내부자(임원·주요주주) 거래 미제공."
