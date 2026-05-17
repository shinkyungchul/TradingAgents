# 한국 증권 전환 설계 (Korea Securities Conversion)

- 날짜: 2026-05-17
- 대상 저장소: `TradingAgents` (v0.2.5)
- 상태: 승인됨 (구현 계획 수립 대기)

## 1. 목표와 범위

TradingAgents를 **한국 증권 전용**으로 완전 전환한다. 미국 시장 데이터 vendor 코드는
물리적으로 제거하지 않고 호출 경로에서만 배제한다(원 저장소 업스트림 동기화 유지).

확정된 요구사항:

- **전환 범위**: 한국 전용 완전 교체 (미국 경로는 기본 비활성)
- **데이터 소스**: 하이브리드
  - 가격·기술지표: FinanceDataReader / pykrx (무료, 키 불필요)
  - 재무·공시: DART OpenAPI (인터페이스만 선구축, 키는 추후 주입) + FinanceDataReader 폴백
  - 뉴스: 네이버 금융 (무료, 키 불필요)
- **소셜/센티먼트 분석가**: 별도 소스 없이 네이버 금융 뉴스 데이터를 공유
- **출력 언어**: 전체 한국어 (내부 에이전트 토론 포함)
- **DART**: 지금은 인터페이스/배선만, `DART_API_KEY` 미설정 시 graceful degradation

비목표(YAGNI): 실시간 체결/주문 연동, 키움 OCX, 별도 티커 정규화 어댑터 레이어,
미국 코드 물리 삭제.

## 2. 아키텍처

핵심 원칙: **에이전트·그래프 코드는 변경하지 않는다.** (예외 1건은 §5의 리플렉션 계층)

데이터 계층(`tradingagents/dataflows`)에 `korea` vendor를 신설하고, 기존
`route_to_vendor()` 추상화를 그대로 활용한다. 한국 모듈이 기존 vendor 함수 시그니처
(포맷된 문자열 반환)를 동일하게 맞추면 9개 분석가/연구원/리스크 노드가 무변경으로 동작한다.

```
tradingagents/dataflows/
├── interface.py            (수정) VENDOR_METHODS에 "korea" 등록, VENDOR_LIST 갱신
├── korea/                  (신규 패키지)
│   ├── __init__.py
│   ├── _common.py          티커 정규화, 시장 분류, 캐시, 공통 포맷터
│   ├── price.py            FDR/pykrx → get_stock_data, get_indicators
│   ├── fundamentals.py     DART(지연)+FDR 폴백 → fundamentals/balance/cashflow/income/insider
│   └── news.py             네이버 금융 → get_news, get_global_news
tradingagents/default_config.py   (수정) data_vendors=korea, benchmark_map(한국),
                                  output_language=Korean, global_news_queries(한국어)
tradingagents/graph/trading_graph.py  (수정) _fetch_returns 한국 수익률 분기 (§5)
```

데이터 흐름(변경 없음):

```
에이전트 → agent_utils 툴 → interface.route_to_vendor("get_stock_data", ...)
        → VENDOR_METHODS["get_stock_data"]["korea"] → korea/price.py
        → (FDR/pykrx) → 기존과 동일한 문자열 포맷 반환
```

## 3. 설정 변경 (`default_config.py`)

모두 기존 `_ENV_OVERRIDES` 메커니즘으로 `TRADINGAGENTS_*` 환경변수 오버라이드 가능.

```python
"data_vendors": {
    "core_stock_apis":      "korea",
    "technical_indicators": "korea",
    "fundamental_data":     "korea",
    "news_data":            "korea",
},
"output_language": "Korean",   # agent_utils가 자동으로 전체 한국어 지시 (코드 변경 불필요)
"benchmark_map": {
    ".KS": "KS11",   # 코스피
    ".KQ": "KQ11",   # 코스닥
    "":    "KS11",   # 접미사 없는 6자리 코드 기본값 = 코스피
},
"benchmark_ticker": None,
"global_news_queries": [
    "한국은행 기준금리 물가",
    "코스피 코스닥 증시 전망",
    "원달러 환율 외국인 수급",
    "반도체 수출 무역수지 경기",
    "정부 부동산 재정 정책",
],
```

변경하지 않는 것: LLM provider/모델, 캐시·메모리 경로, 토론 라운드 수.

## 4. 데이터 모듈 상세

### `korea/_common.py`
- 티커 정규화: `005930`, `005930.KS`, 종목명 → 6자리 KRX 코드 (pykrx 매핑)
- 시장 분류: pykrx로 KOSPI/KOSDAQ 판별 → 벤치마크 결정
- 캐시: `config["data_cache_dir"]` 재사용, `{code}-KRX-{start}-{end}.csv`
- 공통 포맷터: 기존 vendor와 동일한 `# 헤더 + CSV/마크다운` 출력

### `korea/price.py` (FDR/pykrx, 키 불필요)

| 함수 | 시그니처(고정) | 구현 |
|---|---|---|
| `get_stock_data` | `(symbol, start_date, end_date)` | FDR OHLCV → 기존과 동일 CSV 문자열 |
| `get_indicators` | `(symbol, indicator, curr_date, look_back_days)` | `load_ohlcv_kr` → `stockstats.wrap` → 기존 `best_ind_params` 설명표·출력포맷 재사용 |

핵심: `y_finance.py`의 지표 로직을 한국 OHLCV 소스로만 교체 이식. yfinance 고정인
`load_ohlcv()`는 미변경, `load_ohlcv_kr()` 신설. stockstats는 시장 무관이라 지표 13종 그대로.

### `korea/fundamentals.py` (DART 지연, FDR 폴백)

| 함수 | DART 키 있을 때 | DART 키 없을 때 (폴백) |
|---|---|---|
| `get_fundamentals` | DART 기업개황+주요재무 | FDR PER·PBR·시총 등 제한 지표 |
| `get_balance_sheet`/`get_cashflow`/`get_income_statement` | DART `fnlttSinglAcnt` | "DART 키 미설정 — 재무제표 제한" + FDR 가용분 |
| `get_insider_transactions` | DART 임원·주요주주 소유보고 | "DART 키 미설정 — 내부자 거래 미제공" |

degradation 계약: 폴백은 에러가 아니라 분석가가 데이터 한계를 인지·추론할 수 있는
정보성 문자열. `DART_API_KEY` 환경변수 감지 시 DART 경로 자동 활성화.

### `korea/news.py` (네이버 금융, 키 불필요)

| 함수 | 구현 |
|---|---|
| `get_news` | `(ticker, start_date, end_date)` → 네이버 금융 종목뉴스 파싱(`parsel` 재사용), 날짜 필터, 기존 포맷 |
| `get_global_news` | `(curr_date, look_back_days, limit)` → `global_news_queries`(한국어)로 네이버 금융 뉴스 검색 |

소셜/센티먼트 분석가는 별도 소스 없이 이 뉴스 데이터를 공유. 크롤링은 요청 간격·robots
준수, 실패 시 정보성 메시지 반환.

## 5. 티커 규약 · 벤치마크 · 리플렉션

- 표준 입력 = 6자리 KRX 코드(`005930`). `_common`이 `005930.KS`/종목명도 정규화
- 사용: `propagate("005930", "YYYY-MM-DD")`, CLI 동일
- `_resolve_benchmark()`는 config `benchmark_map`만 사용 → §3 설정으로 해결

### 숨은 결함 및 결정 (승인: 옵션 A)

`graph/trading_graph.py`의 `_fetch_returns()`가 vendor 라우터를 거치지 않고
`yf.Ticker(...).history()`를 직접 호출(라인 230–231)한다. 이 함수는 매매 후 실제
수익률·alpha를 계산해 메모리/학습 루프(`reflect_and_remember`)에 사용된다. 한국 6자리
코드는 yfinance에서 실패 → `(None, None, None)` → 한국 종목의 사후 학습이 무음 비활성화.

**결정(A)**: `_fetch_returns()`에 한국 수익률 헬퍼(FDR 기반, `korea/price.py`의 OHLCV
로더 재사용) 분기를 추가한다. 변경은 리플렉션 계층 단일 메서드에 한정(에이전트 무변경
원칙의 명시적 예외 1건). 종목·벤치마크 지수 수익률을 모두 FDR로 조회.

## 6. 의존성 · 오류 처리 · 테스트

### 신규 의존성 (`pyproject.toml`)

| 패키지 | 용도 | 키 |
|---|---|---|
| `finance-datareader` | 한국 OHLCV·종목 리스팅 | 불필요 |
| `pykrx` | 종목코드↔명, KOSPI/KOSDAQ 분류, 지수 | 불필요 |
| `parsel` (기존) | 네이버 금융 뉴스 파싱 | 불필요 |
| DART는 `requests`(기존)로 호출 — 신규 패키지 없음 | 재무·공시 | `DART_API_KEY` (지연) |

미국 vendor 의존성(yfinance/alpha_vantage)은 제거하지 않음(import 안정성). korea 경로는
yfinance 미호출.

### 오류 처리·degradation 계약
- 모든 korea 함수는 예외를 던지지 않고 정보성 문자열 반환(기존 vendor 규약 동일)
- DART 키 미설정 / 크롤링 실패 → 정보성 메시지, 파이프라인 중단 없음
- `route_to_vendor` fallback 체인: korea 단일 vendor, 실패는 정보성 문자열로 흡수

### 테스트 전략
- 단위(mock, 오프라인): 티커 정규화, 시장 분류, 출력 포맷이 기존 vendor 스키마와 일치,
  DART 키 없을 때 degradation 메시지, 날짜 룩어헤드 필터
- 통합(`@pytest.mark.integration`, 네트워크): 삼성전자(005930) 실데이터 가격/지표/뉴스
  각 1건, 평소 스킵·수동 실행
- 회귀: 기존 `tests/`가 미국 vendor 직접 테스트 시 미파손 확인
- 스모크: `propagate("005930", <과거일>)` 1회 완주 + 한국어 출력 확인

### 단계적 검증 순서 (구현 계획에서 분할)
1. `_common` + `price` (가격·지표) — 단독 검증
2. `news` (네이버 금융)
3. `fundamentals` (FDR 폴백 우선, DART stub)
4. `interface.py`/`config` 배선 — 전체 파이프라인 스모크
5. `_fetch_returns` 한국 분기 (리플렉션, §5)

## 7. 미해결/구현 단계 확인 항목
- DART API 응답 스키마 매핑(키 확보 후 통합 테스트로 확정)
- 네이버 금융 뉴스 페이지 DOM 구조(구현 시 실제 확인, 변경 대비 셀렉터 모듈화)
- pykrx/FDR의 휴장일·수정주가 처리가 stockstats 입력과 정합한지 통합 테스트로 검증
