"""한국 vendor 공통 유틸: 티커 정규화, 시장 분류, 캐시 경로."""

import os
import re
from functools import lru_cache

from ..config import get_config
from ..utils import safe_ticker_component

_CODE_RE = re.compile(r"^\d{6}$")
_SUFFIX_RE = re.compile(r"\.(KS|KQ)$", re.IGNORECASE)


@lru_cache(maxsize=1)
def _name_code_maps():
    """{종목명: 코드}, {코드: 시장} 매핑을 1회 구성 후 캐시.

    FDR primary (인증 불필요), pykrx fallback (KRX_ID/PW 필요).
    pykrx는 2025년부터 일부 엔드포인트가 KRX 로그인을 요구해 종목명 lookup이
    실패하므로 FDR를 우선 시도한다.
    """
    try:
        import FinanceDataReader as fdr
        df = fdr.StockListing("KRX")
        if df is None or df.empty:
            raise RuntimeError("FDR StockListing returned empty")
        name_to_code = dict(zip(df["Name"], df["Code"]))
        code_to_market = dict(zip(df["Code"], df["Market"]))
        return name_to_code, code_to_market
    except Exception:
        from pykrx import stock
        name_to_code, code_to_market = {}, {}
        for market in ("KOSPI", "KOSDAQ"):
            for code in stock.get_market_ticker_list(market=market):
                name = stock.get_market_ticker_name(code)
                name_to_code[name] = code
                code_to_market[code] = market
        return name_to_code, code_to_market


def _name_to_code(name: str):
    return _name_code_maps()[0].get(name)


def _market_of(code: str):
    return _name_code_maps()[1].get(code)


def normalize_kr_ticker(symbol: str) -> str:
    """입력을 6자리 KRX 코드로 정규화. 코드/접미사부착코드/종목명 모두 허용."""
    s = symbol.strip()
    s = _SUFFIX_RE.sub("", s)
    if _CODE_RE.match(s):
        return s
    code = _name_to_code(symbol.strip())
    if code:
        return code
    raise ValueError(f"한국 종목 코드/명을 해석할 수 없습니다: {symbol!r}")


def classify_market(code: str) -> str:
    """KOSPI/KOSDAQ 판별. 미상이면 KOSPI 기본값."""
    return _market_of(code) or "KOSPI"


def kr_cache_path(code: str, start: str, end: str) -> str:
    cfg = get_config()
    os.makedirs(cfg["data_cache_dir"], exist_ok=True)
    safe = safe_ticker_component(code)
    return os.path.join(cfg["data_cache_dir"], f"{safe}-KRX-{start}-{end}.csv")
