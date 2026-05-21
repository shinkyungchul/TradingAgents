"""DART OpenAPI 클라이언트. DART_API_KEY 미설정 시 비활성(None 반환)."""

import os

import requests

_BASE = "https://opendart.fss.or.kr/api"


def dart_api_key():
    key = os.environ.get("DART_API_KEY", "").strip()
    return key or None


def fetch_company_overview(code: str):
    """기업개황. 키 없으면 None."""
    key = dart_api_key()
    if not key:
        return None
    resp = requests.get(
        f"{_BASE}/company.json",
        params={"crtfc_key": key, "corp_code": code},
        timeout=10,
    )
    resp.raise_for_status()
    data = resp.json()
    if data.get("status") != "000":
        return None
    return "\n".join(f"{k}: {v}" for k, v in data.items() if v)


def fetch_financial_statement(code: str, freq: str, curr_date: str):
    """단일회사 주요계정 (fnlttSinglAcnt). 키 없으면 None.

    NOTE: corp_code/연도/보고서코드 매핑은 키 확보 후 통합 테스트에서 확정
    (스펙 §7). 키 부재 시 호출되지 않으므로 현재는 인터페이스만.
    """
    key = dart_api_key()
    if not key:
        return None
    year = curr_date[:4]
    reprt = "11011" if freq == "annual" else "11013"
    resp = requests.get(
        f"{_BASE}/fnlttSinglAcnt.json",
        params={"crtfc_key": key, "corp_code": code,
                "bsns_year": year, "reprt_code": reprt},
        timeout=10,
    )
    resp.raise_for_status()
    data = resp.json()
    if data.get("status") != "000":
        return None
    rows = data.get("list", [])
    if not rows:
        return None
    header = list(rows[0].keys())
    lines = [",".join(header)]
    lines += [",".join(str(r.get(h, "")) for h in header) for r in rows]
    return "\n".join(lines)


def fetch_insider(code: str):
    """임원·주요주주 소유보고. 키 없으면 None (구현은 키 확보 후 §7)."""
    key = dart_api_key()
    if not key:
        return None
    return None  # 키 확보 후 elestock/majorstock API 매핑
