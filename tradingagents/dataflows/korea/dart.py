"""DART OpenAPI 클라이언트. DART_API_KEY 미설정 시 비활성(None 반환)."""

import io
import json
import os
import zipfile
from functools import lru_cache
from xml.etree import ElementTree as ET

import requests

from ..config import get_config

_BASE = "https://opendart.fss.or.kr/api"


def dart_api_key():
    key = os.environ.get("DART_API_KEY", "").strip()
    return key or None


def _cache_path() -> str:
    cfg = get_config()
    os.makedirs(cfg["data_cache_dir"], exist_ok=True)
    return os.path.join(cfg["data_cache_dir"], "dart_corp_codes.json")


def _save_cache(mapping: dict) -> None:
    with open(_cache_path(), "w", encoding="utf-8") as fh:
        json.dump(mapping, fh, ensure_ascii=False)


def _download_corp_code_map() -> dict:
    """Fetch CORPCODE.xml from DART (zip-wrapped) → {krx_code: corp_code}."""
    key = dart_api_key()
    if not key:
        raise RuntimeError("DART_API_KEY not set")
    resp = requests.get(
        f"{_BASE}/corpCode.xml",
        params={"crtfc_key": key},
        timeout=30,
    )
    resp.raise_for_status()
    with zipfile.ZipFile(io.BytesIO(resp.content)) as zf:
        with zf.open("CORPCODE.xml") as fh:
            tree = ET.parse(fh)
    mapping: dict = {}
    for item in tree.getroot().findall("list"):
        krx = (item.findtext("stock_code") or "").strip()
        corp = (item.findtext("corp_code") or "").strip()
        if len(krx) == 6 and krx.isdigit() and corp:
            mapping[krx] = corp
    return mapping


@lru_cache(maxsize=1)
def _load_corp_code_map() -> dict:
    """Return {KRX 6-digit code: DART 8-digit corp_code}. Raises on failure."""
    path = _cache_path()
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8") as fh:
            return json.load(fh)
    mapping = _download_corp_code_map()
    _save_cache(mapping)
    return mapping


def to_dart_corp_code(krx_code: str):
    """KRX 종목코드(6자리)를 DART corp_code(8자리)로 변환. 매핑 없으면 None."""
    try:
        return _load_corp_code_map().get(krx_code)
    except Exception:
        return None


def fetch_company_overview_raw(code: str):
    """기업개황 raw dict. 키 없거나 매핑 없거나 실패면 None."""
    key = dart_api_key()
    if not key:
        return None
    corp_code = to_dart_corp_code(code)
    if not corp_code:
        return None
    resp = requests.get(
        f"{_BASE}/company.json",
        params={"crtfc_key": key, "corp_code": corp_code},
        timeout=10,
    )
    resp.raise_for_status()
    data = resp.json()
    if data.get("status") != "000":
        return None
    return data


def fetch_company_overview(code: str):
    """기업개황 (vendor interface, string). 키 없거나 매핑 없으면 None."""
    data = fetch_company_overview_raw(code)
    if not data:
        return None
    return "\n".join(f"{k}: {v}" for k, v in data.items() if v)


def fetch_financial_statement(code: str, freq: str, curr_date: str):
    """단일회사 주요계정 (fnlttSinglAcnt). 키 없거나 매핑 없으면 None."""
    key = dart_api_key()
    if not key:
        return None
    corp_code = to_dart_corp_code(code)
    if not corp_code:
        return None
    year = curr_date[:4]
    reprt = "11011" if freq == "annual" else "11013"
    resp = requests.get(
        f"{_BASE}/fnlttSinglAcnt.json",
        params={"crtfc_key": key, "corp_code": corp_code,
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
    """임원·주요주주 소유보고. 키 없거나 매핑 없으면 None.
    실제 elestock/majorstock 호출은 후속 작업 대상."""
    key = dart_api_key()
    if not key:
        return None
    corp_code = to_dart_corp_code(code)
    if not corp_code:
        return None
    return None  # elestock/majorstock API 매핑은 후속 작업
