# 한국 증권 전환 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** TradingAgents를 한국 증권 전용으로 전환한다 — `korea` 데이터 vendor 신설(FDR/pykrx + DART 지연 + 네이버 금융), 설정 한국화, 리플렉션 계층 한국 분기.

**Architecture:** `tradingagents/dataflows`에 `korea` vendor 패키지를 추가하고 기존 `route_to_vendor()` 추상화로 배선한다. 에이전트·그래프 코드는 무변경(예외: 리플렉션 `_fetch_returns` 단일 메서드). 지표 설명표·계산 엔진은 공유 모듈로 추출해 미국 경로와 DRY 유지.

**Tech Stack:** Python 3.13, FinanceDataReader, pykrx, parsel(기존), stockstats(기존), requests(기존), pytest(unittest + 마커).

**Spec:** `docs/superpowers/specs/2026-05-17-korea-securities-conversion-design.md`

**Branch:** `feature/korea-securities` (이미 생성됨, 설계 문서 커밋 `0b0914d`)

---

## File Structure

신규 생성:
- `tradingagents/dataflows/indicator_engine.py` — 지표 설명표 + OHLCV→지표문자열 순수 엔진 (미국/한국 공유)
- `tradingagents/dataflows/korea/__init__.py` — vendor 함수 export
- `tradingagents/dataflows/korea/_common.py` — 티커 정규화, 시장 분류, 캐시, 포맷터
- `tradingagents/dataflows/korea/price.py` — `get_stock_data`, `get_indicators`, `load_ohlcv_kr`
- `tradingagents/dataflows/korea/fundamentals.py` — fundamentals/balance/cashflow/income/insider (DART 지연 + FDR 폴백)
- `tradingagents/dataflows/korea/news.py` — `get_news`, `get_global_news` (네이버 금융)
- `tradingagents/dataflows/korea/dart.py` — DART OpenAPI 클라이언트 (키 없으면 비활성)
- `tests/test_korea_common.py`, `tests/test_korea_price.py`, `tests/test_korea_news.py`, `tests/test_korea_fundamentals.py`, `tests/test_korea_interface.py`, `tests/test_korea_reflection.py`

수정:
- `pyproject.toml:11-33` — 의존성 추가
- `tradingagents/dataflows/y_finance.py:50-185` — 지표 엔진을 공유 모듈로 위임 (DRY 리팩터)
- `tradingagents/dataflows/interface.py:4-110` — korea vendor 등록
- `tradingagents/default_config.py:72,85-99,111-120` — 기본값 한국화
- `tradingagents/graph/trading_graph.py:214-252` — `_fetch_returns` 한국 분기
- `tests/test_dataflows_config.py:23,51-53` — 기본값 단언 갱신 (회귀)

---

## Task 0: 의존성 추가 및 환경 검증

**Files:**
- Modify: `pyproject.toml:11-33`

- [ ] **Step 1: `pyproject.toml` dependencies에 한국 패키지 추가**

`dependencies = [` 리스트의 `"yfinance>=0.2.63",` 다음 줄에 추가:

```toml
    "finance-datareader>=0.9.96",
    "pykrx>=1.0.51",
```

- [ ] **Step 2: 의존성 동기화**

Run: `cd C:\users\arina\aiprojects\tooja\TradingAgents && uv sync`
Expected: `finance-datareader`, `pykrx` 및 전이 의존성 설치, exit 0

- [ ] **Step 3: import 검증**

Run: `uv run python -c "import FinanceDataReader as fdr; import pykrx; print('FDR/pykrx OK')"`
Expected: `FDR/pykrx OK`

- [ ] **Step 4: Commit**

```bash
git add pyproject.toml uv.lock
git commit -m "build: add finance-datareader and pykrx for Korea vendor"
```

---

## Task 1: 지표 엔진 공유 모듈 추출 (DRY 사전작업)

`y_finance.py`의 함수 내부 지역 변수 `best_ind_params`(라인 59–130)와 날짜 윈도우 로직(라인 137–185)을 순수 모듈로 추출한다. 한국 vendor가 동일 엔진을 재사용해 표 중복을 방지한다.

**Files:**
- Create: `tradingagents/dataflows/indicator_engine.py`
- Test: `tests/test_indicator_engine.py`

- [ ] **Step 1: 실패 테스트 작성**

`tests/test_indicator_engine.py`:

```python
import unittest

import pandas as pd
import pytest

from tradingagents.dataflows.indicator_engine import (
    BEST_IND_PARAMS,
    compute_indicator_window,
)


@pytest.mark.unit
class IndicatorEngineTests(unittest.TestCase):
    def _ohlcv(self):
        dates = pd.date_range("2024-01-01", periods=60, freq="D")
        return pd.DataFrame(
            {
                "Date": dates,
                "Open": range(60),
                "High": range(1, 61),
                "Low": range(60),
                "Close": range(1, 61),
                "Volume": [1000] * 60,
            }
        )

    def test_best_ind_params_contains_known_indicators(self):
        self.assertIn("close_50_sma", BEST_IND_PARAMS)
        self.assertIn("rsi", BEST_IND_PARAMS)

    def test_compute_indicator_window_returns_formatted_string(self):
        out = compute_indicator_window(
            self._ohlcv(), "close_50_sma", "2024-02-20", 5
        )
        self.assertIn("## close_50_sma values", out)
        self.assertIn("2024-02-20:", out)
        self.assertIn("50 SMA", out)  # description appended

    def test_unsupported_indicator_raises(self):
        with self.assertRaises(ValueError):
            compute_indicator_window(self._ohlcv(), "not_an_indicator", "2024-02-20", 5)
```

- [ ] **Step 2: 테스트 실패 확인**

Run: `cd C:\users\arina\aiprojects\tooja\TradingAgents && uv run pytest tests/test_indicator_engine.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'tradingagents.dataflows.indicator_engine'`

- [ ] **Step 3: `indicator_engine.py` 구현**

`y_finance.py:59-130`의 `best_ind_params` 딕셔너리 전체를 `BEST_IND_PARAMS`로 옮기고, 라인 137–219의 윈도우/벌크 로직을 OHLCV DataFrame을 인자로 받는 순수 함수로 재구성:

```python
"""시장 무관 기술지표 엔진 — 미국/한국 vendor 공유."""

from datetime import datetime

import pandas as pd
from dateutil.relativedelta import relativedelta
from stockstats import wrap

# y_finance.py 의 best_ind_params 를 그대로 이전 (13개 지표 설명)
BEST_IND_PARAMS = {
    "close_50_sma": (
        "50 SMA: A medium-term trend indicator. "
        "Usage: Identify trend direction and serve as dynamic support/resistance. "
        "Tips: It lags price; combine with faster indicators for timely signals."
    ),
    "close_200_sma": (
        "200 SMA: A long-term trend benchmark. "
        "Usage: Confirm overall market trend and identify golden/death cross setups. "
        "Tips: It reacts slowly; best for strategic trend confirmation rather than frequent trading entries."
    ),
    "close_10_ema": (
        "10 EMA: A responsive short-term average. "
        "Usage: Capture quick shifts in momentum and potential entry points. "
        "Tips: Prone to noise in choppy markets; use alongside longer averages for filtering false signals."
    ),
    "macd": (
        "MACD: Computes momentum via differences of EMAs. "
        "Usage: Look for crossovers and divergence as signals of trend changes. "
        "Tips: Confirm with other indicators in low-volatility or sideways markets."
    ),
    "macds": (
        "MACD Signal: An EMA smoothing of the MACD line. "
        "Usage: Use crossovers with the MACD line to trigger trades. "
        "Tips: Should be part of a broader strategy to avoid false positives."
    ),
    "macdh": (
        "MACD Histogram: Shows the gap between the MACD line and its signal. "
        "Usage: Visualize momentum strength and spot divergence early. "
        "Tips: Can be volatile; complement with additional filters in fast-moving markets."
    ),
    "rsi": (
        "RSI: Measures momentum to flag overbought/oversold conditions. "
        "Usage: Apply 70/30 thresholds and watch for divergence to signal reversals. "
        "Tips: In strong trends, RSI may remain extreme; always cross-check with trend analysis."
    ),
    "boll": (
        "Bollinger Middle: A 20 SMA serving as the basis for Bollinger Bands. "
        "Usage: Acts as a dynamic benchmark for price movement. "
        "Tips: Combine with the upper and lower bands to effectively spot breakouts or reversals."
    ),
    "boll_ub": (
        "Bollinger Upper Band: Typically 2 standard deviations above the middle line. "
        "Usage: Signals potential overbought conditions and breakout zones. "
        "Tips: Confirm signals with other tools; prices may ride the band in strong trends."
    ),
    "boll_lb": (
        "Bollinger Lower Band: Typically 2 standard deviations below the middle line. "
        "Usage: Indicates potential oversold conditions. "
        "Tips: Use additional analysis to avoid false reversal signals."
    ),
    "atr": (
        "ATR: Averages true range to measure volatility. "
        "Usage: Set stop-loss levels and adjust position sizes based on current market volatility. "
        "Tips: It's a reactive measure, so use it as part of a broader risk management strategy."
    ),
    "vwma": (
        "VWMA: A moving average weighted by volume. "
        "Usage: Confirm trends by integrating price action with volume data. "
        "Tips: Watch for skewed results from volume spikes; use in combination with other volume analyses."
    ),
    "mfi": (
        "MFI: The Money Flow Index is a momentum indicator that uses both price and volume to measure buying and selling pressure. "
        "Usage: Identify overbought (>80) or oversold (<20) conditions and confirm the strength of trends or reversals. "
        "Tips: Use alongside RSI or MACD to confirm signals; divergence between price and MFI can indicate potential reversals."
    ),
}


def _bulk_indicator(ohlcv: pd.DataFrame, indicator: str) -> dict:
    """OHLCV DataFrame 전체에 대해 indicator 를 계산, {date_str: value} 반환."""
    df = wrap(ohlcv.copy())
    df["Date"] = pd.to_datetime(df["Date"]).dt.strftime("%Y-%m-%d")
    df[indicator]  # stockstats lazy 계산 트리거
    result = {}
    for _, row in df.iterrows():
        val = row[indicator]
        result[row["Date"]] = "N/A" if pd.isna(val) else str(val)
    return result


def compute_indicator_window(
    ohlcv: pd.DataFrame,
    indicator: str,
    curr_date: str,
    look_back_days: int,
) -> str:
    """미리 로드된 OHLCV 로 지표 윈도우 문자열 생성 (시장 무관).

    출력 포맷은 y_finance.get_stock_stats_indicators_window 와 동일.
    """
    if indicator not in BEST_IND_PARAMS:
        raise ValueError(
            f"Indicator {indicator} is not supported. "
            f"Please choose from: {list(BEST_IND_PARAMS.keys())}"
        )

    end_date = curr_date
    curr_dt = datetime.strptime(curr_date, "%Y-%m-%d")
    before = curr_dt - relativedelta(days=look_back_days)

    indicator_data = _bulk_indicator(ohlcv, indicator)

    cursor = curr_dt
    lines = []
    while cursor >= before:
        ds = cursor.strftime("%Y-%m-%d")
        value = indicator_data.get(ds, "N/A: Not a trading day (weekend or holiday)")
        lines.append(f"{ds}: {value}")
        cursor = cursor - relativedelta(days=1)

    return (
        f"## {indicator} values from {before.strftime('%Y-%m-%d')} to {end_date}:\n\n"
        + "\n".join(lines)
        + "\n\n\n"
        + BEST_IND_PARAMS.get(indicator, "No description available.")
    )
```

- [ ] **Step 4: 테스트 통과 확인**

Run: `uv run pytest tests/test_indicator_engine.py -v`
Expected: PASS (3 passed)

- [ ] **Step 5: `y_finance.py` 를 공유 엔진에 위임 (DRY)**

`y_finance.py:50-185` 의 `get_stock_stats_indicators_window` 본문을 교체. 기존 `load_ohlcv` 로 데이터를 읽어 공유 엔진에 넘긴다 (지역 `best_ind_params` 딕셔너리 및 `_get_stock_stats_bulk` 제거):

```python
from .stockstats_utils import load_ohlcv
from .indicator_engine import BEST_IND_PARAMS, compute_indicator_window


def get_stock_stats_indicators_window(
    symbol: str,
    indicator: str,
    curr_date: str,
    look_back_days: int,
) -> str:
    if indicator not in BEST_IND_PARAMS:
        raise ValueError(
            f"Indicator {indicator} is not supported. "
            f"Please choose from: {list(BEST_IND_PARAMS.keys())}"
        )
    ohlcv = load_ohlcv(symbol, curr_date)
    return compute_indicator_window(ohlcv, indicator, curr_date, look_back_days)
```

> 라인 59–219 의 `best_ind_params`, `_get_stock_stats_bulk`, 기존 윈도우 루프는 삭제. `get_stockstats_indicator`(라인 222–245, `StockstatsUtils` 사용)는 그대로 둔다.

- [ ] **Step 6: 미국 경로 회귀 확인**

Run: `uv run pytest tests/ -q -m unit`
Expected: 기존 unit 테스트 전부 PASS (지표 리팩터가 미국 경로를 깨지 않음)

- [ ] **Step 7: Commit**

```bash
git add tradingagents/dataflows/indicator_engine.py tradingagents/dataflows/y_finance.py tests/test_indicator_engine.py
git commit -m "refactor: extract shared indicator engine from y_finance"
```

---

## Task 2: `korea/_common.py` — 티커 정규화 · 시장 분류

**Files:**
- Create: `tradingagents/dataflows/korea/__init__.py` (빈 파일)
- Create: `tradingagents/dataflows/korea/_common.py`
- Test: `tests/test_korea_common.py`

- [ ] **Step 1: 실패 테스트 작성**

`tests/test_korea_common.py`:

```python
import unittest
from unittest.mock import patch

import pytest

from tradingagents.dataflows.korea._common import (
    normalize_kr_ticker,
    classify_market,
)


@pytest.mark.unit
class KoreaCommonTests(unittest.TestCase):
    def test_normalize_strips_and_drops_suffix(self):
        self.assertEqual(normalize_kr_ticker(" 005930.KS "), "005930")
        self.assertEqual(normalize_kr_ticker("005930.KQ"), "005930")
        self.assertEqual(normalize_kr_ticker("005930"), "005930")

    def test_normalize_resolves_company_name(self):
        with patch(
            "tradingagents.dataflows.korea._common._name_to_code",
            return_value="005930",
        ):
            self.assertEqual(normalize_kr_ticker("삼성전자"), "005930")

    def test_normalize_rejects_unknown(self):
        with patch(
            "tradingagents.dataflows.korea._common._name_to_code",
            return_value=None,
        ):
            with self.assertRaises(ValueError):
                normalize_kr_ticker("없는종목명")

    def test_classify_market_kospi(self):
        with patch(
            "tradingagents.dataflows.korea._common._market_of",
            return_value="KOSPI",
        ):
            self.assertEqual(classify_market("005930"), "KOSPI")

    def test_classify_market_unknown_defaults_kospi(self):
        with patch(
            "tradingagents.dataflows.korea._common._market_of",
            return_value=None,
        ):
            self.assertEqual(classify_market("999999"), "KOSPI")
```

- [ ] **Step 2: 테스트 실패 확인**

Run: `uv run pytest tests/test_korea_common.py -v`
Expected: FAIL — `ModuleNotFoundError: tradingagents.dataflows.korea._common`

- [ ] **Step 3: 구현**

`tradingagents/dataflows/korea/__init__.py`: 빈 파일 생성.

`tradingagents/dataflows/korea/_common.py`:

```python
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
    """{종목명: 코드}, {코드: 시장} 매핑을 pykrx 로 1회 구성 후 캐시."""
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
```

- [ ] **Step 4: 테스트 통과 확인**

Run: `uv run pytest tests/test_korea_common.py -v`
Expected: PASS (5 passed)

- [ ] **Step 5: Commit**

```bash
git add tradingagents/dataflows/korea/__init__.py tradingagents/dataflows/korea/_common.py tests/test_korea_common.py
git commit -m "feat(korea): ticker normalization and market classification"
```

---

## Task 3: `korea/price.py` — `get_stock_data` (FDR OHLCV)

**Files:**
- Create: `tradingagents/dataflows/korea/price.py`
- Test: `tests/test_korea_price.py`

- [ ] **Step 1: 실패 테스트 작성**

`tests/test_korea_price.py`:

```python
import unittest
from unittest.mock import patch

import pandas as pd
import pytest

from tradingagents.dataflows.korea.price import get_stock_data


def _fdr_df():
    idx = pd.to_datetime(["2024-05-08", "2024-05-09", "2024-05-10"])
    return pd.DataFrame(
        {"Open": [1, 2, 3], "High": [2, 3, 4], "Low": [1, 1, 2],
         "Close": [2, 3, 4], "Volume": [10, 20, 30]},
        index=idx,
    )


@pytest.mark.unit
class KoreaGetStockDataTests(unittest.TestCase):
    def test_returns_csv_with_header(self):
        with patch("tradingagents.dataflows.korea.price.fdr.DataReader",
                   return_value=_fdr_df()), \
             patch("tradingagents.dataflows.korea.price.normalize_kr_ticker",
                   return_value="005930"):
            out = get_stock_data("005930", "2024-05-08", "2024-05-10")
        self.assertIn("# Stock data for 005930", out)
        self.assertIn("Close", out)
        self.assertIn("2024-05-10", out)

    def test_empty_data_message(self):
        with patch("tradingagents.dataflows.korea.price.fdr.DataReader",
                   return_value=pd.DataFrame()), \
             patch("tradingagents.dataflows.korea.price.normalize_kr_ticker",
                   return_value="005930"):
            out = get_stock_data("005930", "2024-05-08", "2024-05-10")
        self.assertIn("No data found", out)
```

- [ ] **Step 2: 테스트 실패 확인**

Run: `uv run pytest tests/test_korea_price.py -v`
Expected: FAIL — `ModuleNotFoundError: tradingagents.dataflows.korea.price`

- [ ] **Step 3: 구현 (get_stock_data + load_ohlcv_kr)**

`tradingagents/dataflows/korea/price.py`:

```python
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
```

- [ ] **Step 4: 테스트 통과 확인**

Run: `uv run pytest tests/test_korea_price.py -v`
Expected: PASS (2 passed)

- [ ] **Step 5: get_indicators 테스트 추가**

`tests/test_korea_price.py` 에 추가:

```python
@pytest.mark.unit
class KoreaGetIndicatorsTests(unittest.TestCase):
    def _ohlcv(self):
        dates = pd.date_range("2024-01-01", periods=80, freq="D")
        return pd.DataFrame({
            "Date": dates, "Open": range(80), "High": range(1, 81),
            "Low": range(80), "Close": range(1, 81), "Volume": [1000] * 80,
        })

    def test_indicators_formatted(self):
        with patch("tradingagents.dataflows.korea.price.load_ohlcv_kr",
                   return_value=self._ohlcv()), \
             patch("tradingagents.dataflows.korea.price.normalize_kr_ticker",
                   return_value="005930"):
            out = get_indicators("005930", "rsi", "2024-03-15", 5)
        self.assertIn("## rsi values", out)
        self.assertIn("RSI", out)

    def test_unsupported_indicator_raises(self):
        with patch("tradingagents.dataflows.korea.price.normalize_kr_ticker",
                   return_value="005930"):
            with self.assertRaises(ValueError):
                get_indicators("005930", "bogus", "2024-03-15", 5)
```

Run: `uv run pytest tests/test_korea_price.py -v`
Expected: PASS (4 passed)

- [ ] **Step 6: Commit**

```bash
git add tradingagents/dataflows/korea/price.py tests/test_korea_price.py
git commit -m "feat(korea): get_stock_data and get_indicators via FinanceDataReader"
```

---

## Task 4: `korea/news.py` — `get_news` · `get_global_news` (네이버 금융)

**Files:**
- Create: `tradingagents/dataflows/korea/news.py`
- Test: `tests/test_korea_news.py`

- [ ] **Step 1: 실패 테스트 작성**

`tests/test_korea_news.py`:

```python
import unittest
from unittest.mock import patch

import pytest

from tradingagents.dataflows.korea.news import get_news, get_global_news

_SAMPLE_HTML = """
<table class="type5">
  <tr><td class="title"><a href="/item/news_read.naver?x=1">삼성전자 호실적 발표</a></td>
      <td class="info">한국경제</td><td class="date">2024.05.09 10:00</td></tr>
  <tr><td class="title"><a href="/item/news_read.naver?x=2">반도체 업황 회복</a></td>
      <td class="info">연합뉴스</td><td class="date">2024.05.10 09:00</td></tr>
</table>
"""


@pytest.mark.unit
class KoreaNewsTests(unittest.TestCase):
    def test_get_news_formats_and_filters(self):
        with patch("tradingagents.dataflows.korea.news._fetch_html",
                   return_value=_SAMPLE_HTML), \
             patch("tradingagents.dataflows.korea.news.normalize_kr_ticker",
                   return_value="005930"):
            out = get_news("005930", "2024-05-09", "2024-05-10")
        self.assertIn("삼성전자 호실적 발표", out)
        self.assertIn("한국경제", out)
        self.assertIn("## 005930", out)

    def test_get_news_no_results(self):
        with patch("tradingagents.dataflows.korea.news._fetch_html",
                   return_value="<table class='type5'></table>"), \
             patch("tradingagents.dataflows.korea.news.normalize_kr_ticker",
                   return_value="005930"):
            out = get_news("005930", "2024-05-09", "2024-05-10")
        self.assertIn("No news found", out)

    def test_get_global_news_uses_config_queries(self):
        with patch("tradingagents.dataflows.korea.news._search_news",
                   return_value=[("코스피 상승", "매일경제", "http://x", "2024-05-10")]):
            out = get_global_news("2024-05-10", 7, 10)
        self.assertIn("코스피 상승", out)
        self.assertIn("## Global Market News", out)

    def test_fetch_failure_is_informational(self):
        with patch("tradingagents.dataflows.korea.news._fetch_html",
                   side_effect=Exception("network down")), \
             patch("tradingagents.dataflows.korea.news.normalize_kr_ticker",
                   return_value="005930"):
            out = get_news("005930", "2024-05-09", "2024-05-10")
        self.assertIn("뉴스 일시 조회 불가", out)
```

- [ ] **Step 2: 테스트 실패 확인**

Run: `uv run pytest tests/test_korea_news.py -v`
Expected: FAIL — `ModuleNotFoundError: tradingagents.dataflows.korea.news`

- [ ] **Step 3: 구현**

`tradingagents/dataflows/korea/news.py`:

```python
"""한국 뉴스 (네이버 금융). 종목 뉴스 + 매크로 뉴스."""

import time
from datetime import datetime, timedelta

import requests
from parsel import Selector

from ._common import normalize_kr_ticker
from ..config import get_config

_HEADERS = {"User-Agent": "Mozilla/5.0 (TradingAgents Korea vendor)"}
_NEWS_URL = "https://finance.naver.com/item/news_news.naver?code={code}"
_SEARCH_URL = "https://finance.naver.com/news/news_search.naver?q={query}"


def _fetch_html(url: str) -> str:
    resp = requests.get(url, headers=_HEADERS, timeout=10)
    resp.encoding = "euc-kr"
    resp.raise_for_status()
    return resp.text


def _parse_rows(html: str):
    sel = Selector(text=html)
    rows = []
    for tr in sel.css("table.type5 tr"):
        title = tr.css("td.title a::text").get()
        info = tr.css("td.info::text").get()
        date = tr.css("td.date::text").get()
        href = tr.css("td.title a::attr(href)").get()
        if not (title and date):
            continue
        rows.append((title.strip(),
                      (info or "Unknown").strip(),
                      ("https://finance.naver.com" + href) if href else "",
                      date.strip()))
    return rows


def get_news(ticker: str, start_date: str, end_date: str) -> str:
    code = normalize_kr_ticker(ticker)
    try:
        html = _fetch_html(_NEWS_URL.format(code=code))
        rows = _parse_rows(html)
    except Exception as e:
        return f"뉴스 일시 조회 불가 ({code}): {e}"

    start_dt = datetime.strptime(start_date, "%Y-%m-%d")
    end_dt = datetime.strptime(end_date, "%Y-%m-%d") + timedelta(days=1)

    body = ""
    count = 0
    for title, source, link, date_str in rows:
        try:
            pub = datetime.strptime(date_str.split()[0], "%Y.%m.%d")
        except ValueError:
            pub = None
        if pub and not (start_dt <= pub <= end_dt):
            continue
        body += f"### {title} (source: {source})\n"
        if link:
            body += f"Link: {link}\n"
        body += "\n"
        count += 1

    if count == 0:
        return f"No news found for {code} between {start_date} and {end_date}"
    return f"## {code} News, from {start_date} to {end_date}:\n\n{body}"


def _search_news(query: str, limit: int):
    html = _fetch_html(_SEARCH_URL.format(query=requests.utils.quote(query)))
    return [(t, s, l, d) for (t, s, l, d) in _parse_rows(html)][:limit]


def get_global_news(curr_date: str, look_back_days=None, limit=None) -> str:
    cfg = get_config()
    look_back_days = look_back_days or cfg["global_news_lookback_days"]
    limit = limit or cfg["global_news_article_limit"]
    queries = cfg["global_news_queries"]

    curr_dt = datetime.strptime(curr_date, "%Y-%m-%d")
    start_str = (curr_dt - timedelta(days=look_back_days)).strftime("%Y-%m-%d")

    seen, body, n = set(), "", 0
    for q in queries:
        try:
            for title, source, link, _date in _search_news(q, limit):
                if title in seen:
                    continue
                seen.add(title)
                body += f"### {title} (source: {source})\n"
                if link:
                    body += f"Link: {link}\n"
                body += "\n"
                n += 1
                if n >= limit:
                    break
        except Exception:
            continue
        time.sleep(0.5)  # 요청 간격 준수
        if n >= limit:
            break

    if n == 0:
        return f"No global news found for {curr_date}"
    return f"## Global Market News, from {start_str} to {curr_date}:\n\n{body}"
```

- [ ] **Step 4: 테스트 통과 확인**

Run: `uv run pytest tests/test_korea_news.py -v`
Expected: PASS (4 passed)

- [ ] **Step 5: Commit**

```bash
git add tradingagents/dataflows/korea/news.py tests/test_korea_news.py
git commit -m "feat(korea): get_news and get_global_news via Naver Finance"
```

---

## Task 5: `korea/dart.py` + `korea/fundamentals.py` — 재무·공시 (DART 지연 + FDR 폴백)

**Files:**
- Create: `tradingagents/dataflows/korea/dart.py`
- Create: `tradingagents/dataflows/korea/fundamentals.py`
- Test: `tests/test_korea_fundamentals.py`

- [ ] **Step 1: 실패 테스트 작성**

`tests/test_korea_fundamentals.py`:

```python
import unittest
from unittest.mock import patch

import pytest

from tradingagents.dataflows.korea.fundamentals import (
    get_fundamentals, get_balance_sheet, get_cashflow,
    get_income_statement, get_insider_transactions,
)


@pytest.mark.unit
class KoreaFundamentalsNoKeyTests(unittest.TestCase):
    def setUp(self):
        self._p = patch("tradingagents.dataflows.korea.dart.dart_api_key",
                         return_value=None)
        self._p.start()
        self._n = patch(
            "tradingagents.dataflows.korea.fundamentals.normalize_kr_ticker",
            return_value="005930")
        self._n.start()

    def tearDown(self):
        self._p.stop()
        self._n.stop()

    def test_fundamentals_fallback_uses_fdr(self):
        with patch("tradingagents.dataflows.korea.fundamentals._fdr_snapshot",
                   return_value={"PER": 12.3, "PBR": 1.4, "시가총액": 4e14}):
            out = get_fundamentals("005930", "2024-05-10")
        self.assertIn("# Company Fundamentals for 005930", out)
        self.assertIn("PER", out)

    def test_statements_degrade_informational(self):
        for fn in (get_balance_sheet, get_cashflow, get_income_statement):
            out = fn("005930", "quarterly", "2024-05-10")
            self.assertIn("DART", out)
            self.assertIn("키 미설정", out)

    def test_insider_degrades_informational(self):
        out = get_insider_transactions("005930")
        self.assertIn("DART", out)
        self.assertIn("미제공", out)


@pytest.mark.unit
class KoreaFundamentalsWithKeyTests(unittest.TestCase):
    def test_balance_sheet_uses_dart_when_key_present(self):
        with patch("tradingagents.dataflows.korea.dart.dart_api_key",
                   return_value="KEY"), \
             patch("tradingagents.dataflows.korea.fundamentals.normalize_kr_ticker",
                   return_value="005930"), \
             patch("tradingagents.dataflows.korea.dart.fetch_financial_statement",
                   return_value="재무상태표 CSV"):
            out = get_balance_sheet("005930", "annual", "2024-05-10")
        self.assertIn("재무상태표 CSV", out)
```

- [ ] **Step 2: 테스트 실패 확인**

Run: `uv run pytest tests/test_korea_fundamentals.py -v`
Expected: FAIL — `ModuleNotFoundError: tradingagents.dataflows.korea.fundamentals`

- [ ] **Step 3: `dart.py` 구현 (키 게이트 + 인터페이스 stub)**

`tradingagents/dataflows/korea/dart.py`:

```python
"""DART OpenAPI 클라이언트. DART_API_KEY 미설정 시 비활성(None 반환)."""

import os

import requests

_BASE = "https://opendart.fss.or.kr/api"


def dart_api_key():
    key = os.environ.get("DART_API_KEY", "").strip()
    return key or None


def fetch_company_overview(code: str) -> str | None:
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


def fetch_financial_statement(code: str, freq: str, curr_date: str) -> str | None:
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


def fetch_insider(code: str) -> str | None:
    """임원·주요주주 소유보고. 키 없으면 None (구현은 키 확보 후 §7)."""
    key = dart_api_key()
    if not key:
        return None
    return None  # 키 확보 후 elestock/majorstock API 매핑
```

- [ ] **Step 4: `fundamentals.py` 구현**

`tradingagents/dataflows/korea/fundamentals.py`:

```python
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
```

- [ ] **Step 5: 테스트 통과 확인**

Run: `uv run pytest tests/test_korea_fundamentals.py -v`
Expected: PASS (5 passed)

- [ ] **Step 6: Commit**

```bash
git add tradingagents/dataflows/korea/dart.py tradingagents/dataflows/korea/fundamentals.py tests/test_korea_fundamentals.py
git commit -m "feat(korea): fundamentals with DART interface and FDR fallback"
```

---

## Task 6: `korea/__init__.py` export + `interface.py` vendor 등록

**Files:**
- Modify: `tradingagents/dataflows/korea/__init__.py`
- Modify: `tradingagents/dataflows/interface.py:4-110`
- Test: `tests/test_korea_interface.py`

- [ ] **Step 1: 실패 테스트 작성**

`tests/test_korea_interface.py`:

```python
import copy
import unittest
from unittest.mock import patch

import pytest

import tradingagents.default_config as dc
from tradingagents.dataflows.config import set_config
from tradingagents.dataflows import interface


@pytest.mark.unit
class KoreaVendorRoutingTests(unittest.TestCase):
    def setUp(self):
        cfg = copy.deepcopy(dc.DEFAULT_CONFIG)
        cfg["data_vendors"] = {
            "core_stock_apis": "korea", "technical_indicators": "korea",
            "fundamental_data": "korea", "news_data": "korea",
        }
        set_config(cfg)

    def test_korea_in_vendor_list(self):
        self.assertIn("korea", interface.VENDOR_LIST)

    def test_route_get_stock_data_to_korea(self):
        with patch("tradingagents.dataflows.korea.price.get_stock_data",
                   return_value="KR-OK") as m:
            result = interface.route_to_vendor(
                "get_stock_data", "005930", "2024-05-08", "2024-05-10")
        self.assertEqual(result, "KR-OK")
        m.assert_called_once()

    def test_route_get_news_to_korea(self):
        with patch("tradingagents.dataflows.korea.news.get_news",
                   return_value="KR-NEWS") as m:
            result = interface.route_to_vendor(
                "get_news", "005930", "2024-05-08", "2024-05-10")
        self.assertEqual(result, "KR-NEWS")
        m.assert_called_once()
```

- [ ] **Step 2: 테스트 실패 확인**

Run: `uv run pytest tests/test_korea_interface.py -v`
Expected: FAIL — `AssertionError: 'korea' not in VENDOR_LIST`

- [ ] **Step 3: `korea/__init__.py` export 작성**

`tradingagents/dataflows/korea/__init__.py` (빈 파일을 교체):

```python
from .price import get_stock_data, get_indicators
from .news import get_news, get_global_news
from .fundamentals import (
    get_fundamentals,
    get_balance_sheet,
    get_cashflow,
    get_income_statement,
    get_insider_transactions,
)

__all__ = [
    "get_stock_data", "get_indicators", "get_news", "get_global_news",
    "get_fundamentals", "get_balance_sheet", "get_cashflow",
    "get_income_statement", "get_insider_transactions",
]
```

- [ ] **Step 4: `interface.py` 에 korea import 추가**

`interface.py:25` (`from .alpha_vantage_common import AlphaVantageRateLimitError` 다음) 에 추가:

```python
from .korea import (
    get_stock_data as get_korea_stock,
    get_indicators as get_korea_indicators,
    get_fundamentals as get_korea_fundamentals,
    get_balance_sheet as get_korea_balance_sheet,
    get_cashflow as get_korea_cashflow,
    get_income_statement as get_korea_income_statement,
    get_news as get_korea_news,
    get_global_news as get_korea_global_news,
    get_insider_transactions as get_korea_insider_transactions,
)
```

- [ ] **Step 5: `VENDOR_LIST` 갱신** (`interface.py:63-66`)

```python
VENDOR_LIST = [
    "korea",
    "yfinance",
    "alpha_vantage",
]
```

- [ ] **Step 6: `VENDOR_METHODS` 각 항목에 korea 추가** (`interface.py:69-110`)

각 메서드 dict에 `"korea": ...` 키를 추가:

```python
    "get_stock_data": {
        "korea": get_korea_stock,
        "alpha_vantage": get_alpha_vantage_stock,
        "yfinance": get_YFin_data_online,
    },
    "get_indicators": {
        "korea": get_korea_indicators,
        "alpha_vantage": get_alpha_vantage_indicator,
        "yfinance": get_stock_stats_indicators_window,
    },
    "get_fundamentals": {
        "korea": get_korea_fundamentals,
        "alpha_vantage": get_alpha_vantage_fundamentals,
        "yfinance": get_yfinance_fundamentals,
    },
    "get_balance_sheet": {
        "korea": get_korea_balance_sheet,
        "alpha_vantage": get_alpha_vantage_balance_sheet,
        "yfinance": get_yfinance_balance_sheet,
    },
    "get_cashflow": {
        "korea": get_korea_cashflow,
        "alpha_vantage": get_alpha_vantage_cashflow,
        "yfinance": get_yfinance_cashflow,
    },
    "get_income_statement": {
        "korea": get_korea_income_statement,
        "alpha_vantage": get_alpha_vantage_income_statement,
        "yfinance": get_yfinance_income_statement,
    },
    "get_news": {
        "korea": get_korea_news,
        "alpha_vantage": get_alpha_vantage_news,
        "yfinance": get_news_yfinance,
    },
    "get_global_news": {
        "korea": get_korea_global_news,
        "yfinance": get_global_news_yfinance,
        "alpha_vantage": get_alpha_vantage_global_news,
    },
    "get_insider_transactions": {
        "korea": get_korea_insider_transactions,
        "alpha_vantage": get_alpha_vantage_insider_transactions,
        "yfinance": get_yfinance_insider_transactions,
    },
```

- [ ] **Step 7: 테스트 통과 확인**

Run: `uv run pytest tests/test_korea_interface.py -v`
Expected: PASS (3 passed)

- [ ] **Step 8: Commit**

```bash
git add tradingagents/dataflows/korea/__init__.py tradingagents/dataflows/interface.py tests/test_korea_interface.py
git commit -m "feat(korea): register korea vendor in route_to_vendor"
```

---

## Task 7: `default_config.py` 한국 기본값 + 회귀 테스트 갱신

**Files:**
- Modify: `tradingagents/default_config.py:72,85-99,111-120`
- Modify: `tests/test_dataflows_config.py:23,51-53`
- Test: `tests/test_korea_config.py`

- [ ] **Step 1: 실패 테스트 작성**

`tests/test_korea_config.py`:

```python
import unittest

import pytest

import tradingagents.default_config as dc


@pytest.mark.unit
class KoreaDefaultConfigTests(unittest.TestCase):
    def test_data_vendors_default_korea(self):
        for k in ("core_stock_apis", "technical_indicators",
                  "fundamental_data", "news_data"):
            self.assertEqual(dc.DEFAULT_CONFIG["data_vendors"][k], "korea")

    def test_output_language_korean(self):
        self.assertEqual(dc.DEFAULT_CONFIG["output_language"], "Korean")

    def test_benchmark_map_has_korea(self):
        bm = dc.DEFAULT_CONFIG["benchmark_map"]
        self.assertEqual(bm[".KS"], "KS11")
        self.assertEqual(bm[".KQ"], "KQ11")
        self.assertEqual(bm[""], "KS11")

    def test_global_news_queries_korean(self):
        q = dc.DEFAULT_CONFIG["global_news_queries"]
        self.assertTrue(any("코스피" in s for s in q))
```

- [ ] **Step 2: 테스트 실패 확인**

Run: `uv run pytest tests/test_korea_config.py -v`
Expected: FAIL — `AssertionError: 'yfinance' != 'korea'`

- [ ] **Step 3: `default_config.py:72` output_language 변경**

```python
    "output_language": "Korean",
```

- [ ] **Step 4: `default_config.py:85-91` global_news_queries 변경**

```python
    "global_news_queries": [
        "한국은행 기준금리 물가",
        "코스피 코스닥 증시 전망",
        "원달러 환율 외국인 수급",
        "반도체 수출 무역수지 경기",
        "정부 부동산 재정 정책",
    ],
```

- [ ] **Step 5: `default_config.py:94-99` data_vendors 변경**

```python
    "data_vendors": {
        "core_stock_apis": "korea",
        "technical_indicators": "korea",
        "fundamental_data": "korea",
        "news_data": "korea",
    },
```

- [ ] **Step 6: `default_config.py:111-120` benchmark_map 변경**

```python
    "benchmark_map": {
        ".KS": "KS11",   # 코스피
        ".KQ": "KQ11",   # 코스닥
        "":    "KS11",   # 접미사 없는 6자리 코드 = 코스피
    },
```

- [ ] **Step 7: 회귀 — `test_dataflows_config.py` 단언 갱신**

`tests/test_dataflows_config.py:23` 변경:

```python
        self.assertEqual(fresh["data_vendors"]["core_stock_apis"], "korea")
```

`tests/test_dataflows_config.py:51-53` 변경:

```python
        self.assertEqual(fresh["data_vendors"]["technical_indicators"], "korea")
        self.assertEqual(fresh["data_vendors"]["fundamental_data"], "korea")
        self.assertEqual(fresh["data_vendors"]["news_data"], "korea")
```

- [ ] **Step 8: 테스트 통과 + 회귀 확인**

Run: `uv run pytest tests/test_korea_config.py tests/test_dataflows_config.py -v`
Expected: PASS (전부)

- [ ] **Step 9: Commit**

```bash
git add tradingagents/default_config.py tests/test_korea_config.py tests/test_dataflows_config.py
git commit -m "feat(korea): default config to Korean market; update config regression tests"
```

---

## Task 8: `trading_graph.py` — `_fetch_returns` 한국 분기 (리플렉션)

**Files:**
- Modify: `tradingagents/graph/trading_graph.py:214-252`
- Test: `tests/test_korea_reflection.py`

- [ ] **Step 1: 실패 테스트 작성**

`tests/test_korea_reflection.py`:

```python
import unittest
from unittest.mock import MagicMock, patch

import pandas as pd
import pytest

from tradingagents.graph.trading_graph import TradingAgentsGraph


def _series(prices):
    return pd.DataFrame({"Close": prices},
                        index=pd.date_range("2024-05-10", periods=len(prices)))


@pytest.mark.unit
class KoreaFetchReturnsTests(unittest.TestCase):
    def test_korean_ticker_uses_fdr_not_yfinance(self):
        g = MagicMock(spec=TradingAgentsGraph)
        with patch("tradingagents.graph.trading_graph._is_korean_ticker",
                   return_value=True), \
             patch("tradingagents.graph.trading_graph._fdr_returns",
                   side_effect=[_series([100, 101, 102, 103, 104, 105]),
                                _series([200, 201, 202, 203, 204, 205])]) as fdr_m, \
             patch("yfinance.Ticker") as yf_m:
            raw, alpha, days = TradingAgentsGraph._fetch_returns(
                g, "005930", "2024-05-10", 5, benchmark="KS11")
        self.assertIsNotNone(raw)
        self.assertIsNotNone(alpha)
        yf_m.assert_not_called()
        self.assertEqual(fdr_m.call_count, 2)

    def test_us_ticker_still_uses_yfinance(self):
        g = MagicMock(spec=TradingAgentsGraph)
        with patch("tradingagents.graph.trading_graph._is_korean_ticker",
                   return_value=False), \
             patch("yfinance.Ticker") as yf_m:
            yf_m.return_value.history.return_value = _series([10, 11, 12, 13, 14, 15])
            raw, alpha, days = TradingAgentsGraph._fetch_returns(
                g, "NVDA", "2024-05-10", 5, benchmark="SPY")
        yf_m.assert_called()
        self.assertIsNotNone(raw)
```

- [ ] **Step 2: 테스트 실패 확인**

Run: `uv run pytest tests/test_korea_reflection.py -v`
Expected: FAIL — `AttributeError: module ... has no attribute '_is_korean_ticker'`

- [ ] **Step 3: `trading_graph.py` 에 한국 헬퍼 추가**

`trading_graph.py:12` (`logger = logging.getLogger(__name__)` 다음, import 블록 아래) 에 모듈 함수 추가:

```python
import re as _re

_KR_CODE_RE = _re.compile(r"^\d{6}(\.(KS|KQ))?$", _re.IGNORECASE)
_KR_BENCHMARKS = {"KS11", "KQ11"}


def _is_korean_ticker(ticker: str, benchmark: str = "") -> bool:
    """6자리 코드(.KS/.KQ 허용) 또는 한국 지수 벤치마크면 True."""
    t = (ticker or "").strip()
    return bool(_KR_CODE_RE.match(t)) or benchmark in _KR_BENCHMARKS


def _fdr_returns(symbol: str, start: str, end: str):
    """FDR 종가 시계열 (한국 종목/지수). 실패 시 None."""
    import FinanceDataReader as fdr

    df = fdr.DataReader(symbol, start, end)
    if df is None or df.empty or "Close" not in df.columns:
        return None
    return df
```

- [ ] **Step 4: `_fetch_returns` 본문에 한국 분기 삽입**

`trading_graph.py:225` (`try:` 블록 내부, `start = datetime.strptime(...)` 직후, `stock = yf.Ticker(...)` 라인 **앞**) 에 분기 추가. 기존 yfinance 경로는 `else` 로 유지:

```python
        try:
            start = datetime.strptime(trade_date, "%Y-%m-%d")
            end = start + timedelta(days=holding_days + 7)
            end_str = end.strftime("%Y-%m-%d")

            if _is_korean_ticker(ticker, benchmark):
                stock = _fdr_returns(ticker, trade_date, end_str)
                bench = _fdr_returns(benchmark, trade_date, end_str)
                if stock is None or bench is None:
                    return None, None, None
            else:
                stock = yf.Ticker(ticker).history(start=trade_date, end=end_str)
                bench = yf.Ticker(benchmark).history(start=trade_date, end=end_str)

            if len(stock) < 2 or len(bench) < 2:
                return None, None, None
            # ... 이하 기존 raw/alpha 계산 로직 그대로 유지 ...
```

> 라인 236–246 의 `actual_days`/`raw`/`bench_ret`/`alpha` 계산은 변경 없음 — `stock`/`bench` 둘 다 `Close` 컬럼 DataFrame이라 동일하게 동작.

- [ ] **Step 5: 테스트 통과 확인**

Run: `uv run pytest tests/test_korea_reflection.py -v`
Expected: PASS (2 passed)

- [ ] **Step 6: 미국 리플렉션 회귀 확인**

Run: `uv run pytest tests/test_memory_log.py -v`
Expected: PASS (US 벤치마크/_fetch_returns 테스트 무파손 — 한국 분기는 게이팅됨)

- [ ] **Step 7: Commit**

```bash
git add tradingagents/graph/trading_graph.py tests/test_korea_reflection.py
git commit -m "feat(korea): Korean branch in _fetch_returns reflection layer"
```

---

## Task 9: 전체 회귀 + 스모크 검증

**Files:**
- Test: `tests/test_korea_smoke.py`

- [ ] **Step 1: 전체 unit 스위트 실행**

Run: `cd C:\users\arina\aiprojects\tooja\TradingAgents && uv run pytest tests/ -q -m unit`
Expected: 전부 PASS. 실패 시 해당 테스트를 systematic-debugging 으로 수정 후 재실행.

- [ ] **Step 2: 스모크 테스트 작성 (한국어 출력 지시 확인)**

`tests/test_korea_smoke.py`:

```python
import copy
import unittest

import pytest

import tradingagents.default_config as dc
from tradingagents.dataflows.config import set_config
from tradingagents.agents.utils.agent_utils import get_language_instruction


@pytest.mark.smoke
class KoreaSmokeTests(unittest.TestCase):
    def test_korean_language_directive_active(self):
        set_config(copy.deepcopy(dc.DEFAULT_CONFIG))
        directive = get_language_instruction()
        self.assertIn("Korean", directive)
```

> `get_language_instruction` (`agent_utils.py:23-36`) 은 `output_language≠English` 일 때 `" Write your entire response in {lang}."` 를 반환한다. `output_language=Korean` 기본값에서 `"Korean"` 포함 문자열이 나와야 한다.

- [ ] **Step 3: 스모크 실행**

Run: `uv run pytest tests/test_korea_smoke.py -v -m smoke`
Expected: PASS

- [ ] **Step 4: (선택, 네트워크) 실데이터 통합 점검**

Run: `uv run python -c "from tradingagents.dataflows.korea.price import get_stock_data; print(get_stock_data('005930','2024-05-02','2024-05-10')[:200])"`
Expected: 삼성전자 OHLCV CSV 헤더 출력 (네트워크 필요, 실패 시 FDR/네이버 가용성 확인 — 파이프라인 결함 아님)

- [ ] **Step 5: 최종 Commit**

```bash
git add tests/test_korea_smoke.py
git commit -m "test(korea): smoke test for Korean output directive"
```

---

## Self-Review (작성자 점검 결과)

**Spec 커버리지:**
- §2 아키텍처(korea vendor, 무변경 원칙) → Task 2–8
- §3 설정(data_vendors/output_language/benchmark/queries) → Task 7
- §4 price/indicators → Task 1,3 / fundamentals(DART 지연+FDR) → Task 5 / news(네이버) → Task 4
- §5 티커 규약·`_fetch_returns` 한국 분기(옵션 A) → Task 2,8
- §6 의존성 → Task 0 / degradation 계약 → Task 4,5 / 테스트 전략 → 각 Task + Task 9 / 단계 순서 → Task 1→9 매핑
- §7 미해결(DART 스키마·네이버 DOM) → Task 5 주석 + Task 9 Step4 에 명시적 지연 처리
- 갭 없음.

**플레이스홀더:** DART `fetch_financial_statement`/`fetch_insider` 의 "키 확보 후 §7" 주석은 스펙이 명시한 의도적 지연(키 미설정 시 미호출). 키 없는 경로(폴백·정보성 메시지)는 완전 구현·테스트됨 → 플레이스홀더 아님.

**타입 일관성:** vendor 함수 시그니처가 기존 `VENDOR_METHODS` 호출 규약(문자열 반환)과 일치. `normalize_kr_ticker`/`classify_market`/`load_ohlcv_kr`/`compute_indicator_window`/`_is_korean_ticker`/`_fdr_returns` 명칭이 정의 Task와 사용 Task에서 동일.

**회귀:** `test_dataflows_config.py` 단언 변경(Task 7), `_fetch_returns` 게이팅으로 미국 경로 무영향(Task 8 Step6) 명시.
