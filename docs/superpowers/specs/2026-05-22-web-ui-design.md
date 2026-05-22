# TradingAgents Web UI 설계

- 날짜: 2026-05-22
- 대상 저장소: `TradingAgents` (브랜치 `feature/korea-securities` 또는 분리 브랜치)
- 상태: brainstorming 완료, 사용자 5개 섹션 모두 승인. 구현 계획 작성 대기.

## 1. 목표와 범위

기존 CLI (`cli/main.py`)와 동일한 분석 능력을 브라우저에서 사용한다.
한국 시장 vendor(`feature/korea-securities`)와 DART corp_code 매핑 위에 얇은 웹 레이어를 추가한다.

**확정된 요구사항:**
- 레이아웃: **종목 탐색 중심** — 검색 → 차트·기본정보 → 분석 실행 → 결과 (옵션 C).
- 프레임워크: **Streamlit**.
- 진행 표시: **단계별 체크리스트** (분석가 9명 ✅/🔄/⬜).
- 결과 배치: **수평 탭** (최종 결정 + 분석가별 보고서).
- 히스토리: **SQLite 자동 저장** + 사이드바 패널, 클릭 시 다시 로드.
- 모델 선택: **사이드바 드롭다운** (provider / deep / quick).
- 배포: **로컬만** (127.0.0.1). 인증·HTTPS 미적용.

**비목표 (YAGNI):**
- 외부 배포 / 인증 / 멀티 사용자.
- LLM token-level streaming.
- 키 입력 UI (보안 부담 + .env 기존 활용).
- 차트 위에 지표 오버레이.

## 2. 아키텍처

기존 `tradingagents/`·`cli/` 는 변경하지 않는다. webui는 그 위 얇은 layer.

```
TradingAgents/
└── webui/                          # 신규 패키지
    ├── __init__.py
    ├── app.py                       # Streamlit 진입점 (streamlit run webui/app.py)
    ├── runner.py                    # subprocess wrapper — propagate를 별도 프로세스로 실행
    ├── _runner_entry.py             # subprocess 안에서 실행되는 진입 스크립트
    ├── db.py                        # sqlite3 wrapper — 분석 히스토리 CRUD
    ├── parser.py                    # propagate stdout → 분석가 상태/보고서 추출
    ├── views/
    │   ├── __init__.py
    │   ├── sidebar.py               # 모델 선택 + 히스토리 패널
    │   ├── search.py                # 종목 검색 + 가격 차트 + 기본 정보 (Plotly)
    │   ├── run_panel.py             # 분석 실행 폼 + 진행 체크리스트
    │   └── results.py               # 결과 탭 (최종 결정 + 분석가 보고서)
    └── ANALYSTS.py                  # 분석가 단계 정의 상수 (CLI MessageBuffer와 일치)

tests/
├── test_webui_db.py                 # DB CRUD
├── test_webui_parser.py             # stdout 파싱 로직
├── test_webui_runner.py             # subprocess wrapper (모킹)
└── test_webui_search.py             # 종목 검색·차트 (FDR 모킹)

pyproject.toml                       # streamlit, plotly 추가
```

## 3. 컴포넌트 구성 (UI)

```
┌─────────────────────────────────────────────────────────────────────┐
│  TradingAgents · Korea                                              │
├──────────┬──────────────────────────────────────────────────────────┤
│  ⚙️ 설정    │  🔍 종목 검색: [005930 / 삼성전자] [조회]                  │
│  Provider │  ┌────────────────────────────┬────────────────────────┐│
│  Deep llm │  │  📈 Plotly Candlestick     │  📋 기본 정보 (DART)    ││
│  Quick llm│  │  (1Y / 6M / 1M 토글)       │  · 시장·시총·CEO·1Q이익 ││
│  ────────│  └────────────────────────────┴────────────────────────┘│
│  📜 히스토리│                                                          │
│  · 178320  │  🤖 분석 실행                                             │
│  · 005930  │  기준일 [2026-05-21▾] [▶ 분석 시작]                       │
│  · 000660  │  ┌─ 진행 ────────────────────────────────────────────┐ │
│            │  │ ✅ Market   ✅ Sentiment   🔄 News   ⬜ Fundamentals│ │
│            │  │ ⬜ Bull/Bear   ⬜ Trader   ⬜ Risk(3)   ⬜ Manager  │ │
│            │  └─────────────────────────────────────────────────────┘ │
│            │                                                          │
│            │  📊 결과 (완료 후)                                        │
│            │  [🎯 최종결정] [Market] [Sentiment] [News] [Fundamentals]│
│            │  [Bull/Bear] [Trader] [Risk] [Manager]                   │
└──────────┴──────────────────────────────────────────────────────────┘
```

각 컴포넌트의 단일 책임:
- `views/sidebar.py` — provider/모델 selectbox, 히스토리 목록 (run_id 클릭 → query param 갱신).
- `views/search.py` — `normalize_kr_ticker` → FDR `DataReader`·`StockListing` → Plotly candlestick + DART overview.
- `views/run_panel.py` — 입력 폼, "분석 시작" 액션, 진행 체크리스트 (DB polling).
- `views/results.py` — `st.tabs(...)` 안에 분석가별 마크다운 보고서. 첫 탭은 최종 결정 강조.

## 4. 데이터 흐름

```
[사용자가 "분석 시작" 클릭]
  ↓
app.py — 입력값 검증 → db.create_run(run_id, ticker, date, status="running")
  ↓
runner.start(run_id, ticker, date, env_overrides)
  ↓
subprocess.Popen(["uv", "run", "--env-file", ".env",
                  "python", "-X", "utf8",
                  "webui/_runner_entry.py", run_id, ticker, date],
                 stdout=PIPE, stderr=PIPE, env=overlay)
  ↓ stdout 한 줄씩
parser.parse_line(line) → {"event": "analyst_start" | "analyst_done"
                          | "report_chunk" | "final_decision" | "error", ...}
  ↓
db.update_run / db.append_report
  ↓ (Streamlit 1초 polling, st.rerun)
app.py loop — db.get_run(run_id) 읽어 화면 갱신
  ↓ status == "completed" 또는 "failed" → polling 종료
```

**핵심 결정:**
- **상태는 SQLite가 SSOT**. Streamlit은 매 rerun마다 DB만 읽음. 메모리 race 없음.
- **runner는 OS process** (thread X). 페이지 새로고침해도 분석은 계속. PID로 추적.
- **취소**: 사이드바 버튼 → `runner.cancel(run_id)` → `Process.terminate()`.

### 4.1 SQLite 스키마

```sql
CREATE TABLE runs (
  run_id           TEXT PRIMARY KEY,         -- uuid4
  ticker           TEXT NOT NULL,
  trade_date       TEXT NOT NULL,            -- YYYY-MM-DD
  status           TEXT NOT NULL,            -- running | completed | failed | cancelled
  pid              INTEGER,
  llm_provider     TEXT,
  deep_llm         TEXT,
  quick_llm        TEXT,
  started_at       TEXT NOT NULL,
  finished_at      TEXT,
  final_action     TEXT,                     -- BUY | HOLD | SELL
  final_reasoning  TEXT,
  stop_loss        REAL,
  position_sizing  TEXT,
  error_message    TEXT
);

CREATE TABLE analyst_progress (
  run_id           TEXT NOT NULL,
  analyst          TEXT NOT NULL,            -- Market / Sentiment / News / ...
  status           TEXT NOT NULL,            -- pending | running | done
  report           TEXT,                     -- 누적 마크다운
  updated_at       TEXT NOT NULL,
  PRIMARY KEY (run_id, analyst),
  FOREIGN KEY (run_id) REFERENCES runs(run_id)
);
```

캐시 경로: `data_cache_dir/webui.sqlite3`.

### 4.2 stdout 파서 규약

`_runner_entry.py`는 propagate 도중 다음 라인 포맷을 stdout에 emit:

```
::WEBUI::analyst_start::Market
::WEBUI::analyst_done::Market
::WEBUI::report_chunk::Market::base64(text)
::WEBUI::final::SELL::base64(reasoning)::68000::base64(position_sizing)
::WEBUI::error::base64(message)
```

`base64`는 줄바꿈·구분자 충돌 회피용. parser는 prefix `::WEBUI::`만 수집하고 나머지 stdout은 무시(로그용).

## 5. 에러 처리

| 상황 | 동작 |
|------|------|
| 종목 코드 무효 (FDR fail) | 차트 영역에 안내, 분석 버튼 비활성 |
| 한국어 종목명 해석 실패 | `normalize_kr_ticker` ValueError → 동일 안내 |
| 기준일이 미래 | 입력 검증 시 차단 |
| LLM 키 누락 | 분석 시작 클릭 시 사전 체크, provider별 메시지 |
| DART 키 없음 | 사이드바 노란 배너, 분석은 진행 (FDR 폴백) |
| 네이버 뉴스 일시 장애 | 기존 graceful, 보고서에 "뉴스 일시 조회 불가" |
| subprocess 비정상 종료 | `returncode != 0` → status=failed, stderr 마지막 200자 노출 |
| 페이지 새로고침 도중 | `runner.is_alive(pid)` → 살아있으면 polling 재개, 죽었으면 status=failed |
| SQLite 락 / 동시 분석 | run_id PK로 isolation, 동시 허용하되 1개 권장 안내 |
| 토큰·rate limit | LLM 예외가 stderr → status=failed + 메시지 |

원칙:
- 사용자 에러(입력)는 즉시 inline.
- 시스템 에러(키·네트워크)는 명확한 메시지 + 복구 가이드.
- 데이터 부재는 graceful degrade.

## 6. 테스트 전략

| 영역 | 방식 | 파일 |
|------|------|------|
| DB CRUD | unit, `:memory:` sqlite | `tests/test_webui_db.py` |
| stdout 파서 | unit, fixture 문자열 | `tests/test_webui_parser.py` |
| subprocess runner | unit + 모킹 (`subprocess.Popen` patch) | `tests/test_webui_runner.py` |
| 종목 검색·차트 | unit, FDR 모킹 | `tests/test_webui_search.py` |
| UI 자체 (Streamlit) | manual smoke | README 절차 |

목표: 핵심 로직(DB/파서/runner) **80%+** 커버리지. UI는 수동 smoke.

## 7. 의존성 변경

`pyproject.toml`:

```toml
dependencies = [
    # ... 기존 ...
    "streamlit>=1.40.0",
    "plotly>=5.24.0",
]
```

(`finance-datareader`, `pykrx` 등은 이미 추가됨.)

## 8. 단계 순서 (구현 계획용 힌트)

1. webui 디렉토리·`__init__.py` 스캐폴딩
2. `db.py` — TDD (스키마·CRUD)
3. `parser.py` — TDD (라인 분류, base64 디코드)
4. `_runner_entry.py` — propagate 호출 + `::WEBUI::` 라인 emit
5. `runner.py` — subprocess wrapper, parser와 결합, DB 업데이트
6. `views/sidebar.py` — 모델·히스토리
7. `views/search.py` — 종목 검색·차트·기본정보
8. `views/run_panel.py` — 실행 폼·진행 체크리스트
9. `views/results.py` — 결과 탭
10. `app.py` — 라우팅·polling 루프
11. README에 streamlit 실행·smoke 절차 추가
12. 전체 unit 회귀 + smoke 한 사이클

## 9. 미해결·후속 작업

- StockTwits·Reddit sentiment 소스가 코드에 잔존 (graceful pass) → 별도 후속에서 네이버 뉴스로 fold-in.
- 차트 지표 오버레이 (이동평균, RSI 등) — 향후 옵션.
- 외부 배포 (Streamlit Cloud / VPS) — 별도 spec.
- DART `fetch_insider`의 elestock/majorstock 매핑 — 별도 후속.
