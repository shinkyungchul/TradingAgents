# TradingAgents Web UI Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Streamlit 기반 종목 탐색 중심 웹 UI 구현 — CLI propagate 능력을 브라우저에서 사용, 진행 체크리스트·SQLite 히스토리·DART/FDR 차트 통합.

**Architecture:** `webui/` 신규 패키지. propagate는 subprocess (`Popen`)으로 격리 실행, stdout `::WEBUI::` 프로토콜로 진행 이벤트 emit. SQLite가 SSOT — Streamlit은 매 rerun 시 DB만 읽음. tradingagents/·cli/는 수정하지 않음.

**Tech Stack:** Streamlit 1.40+, Plotly 5.24+, SQLite3 (stdlib), FinanceDataReader, pykrx, subprocess.Popen, uv, pytest.

**Spec reference:** `docs/superpowers/specs/2026-05-22-web-ui-design.md`

**Branch:** `feature/korea-securities` (이어서 작업) 또는 분리 브랜치 `feature/webui` (사용자 선택).

---

## File Structure

```
webui/                              # 신규 패키지
├── __init__.py                     # 빈 패키지 마커
├── ANALYSTS.py                     # 진행 단계 8개 상수 (Task 0)
├── db.py                           # sqlite3 CRUD (Task 1)
├── parser.py                       # ::WEBUI:: stdout 파싱 (Task 2)
├── _runner_entry.py                # subprocess 진입점, propagate + emit (Task 3)
├── runner.py                       # Popen wrapper + DB 업데이트 (Task 4)
├── views/
│   ├── __init__.py
│   ├── sidebar.py                  # 모델 select + 히스토리 (Task 5)
│   ├── search.py                   # 검색·차트·기본정보 (Task 6)
│   ├── run_panel.py                # 실행 폼·체크리스트 (Task 7)
│   └── results.py                  # 결과 탭 (Task 8)
└── app.py                          # Streamlit 엔트리·polling (Task 9)

tests/
├── test_webui_db.py
├── test_webui_parser.py
├── test_webui_runner.py
├── test_webui_runner_entry.py
└── test_webui_search.py

pyproject.toml                       # streamlit + plotly 추가
README.md                            # 실행 절차 추가 (Task 10)
```

각 파일의 단일 책임:
- **ANALYSTS.py** — 진행 단계 정의(8단계), CLI MessageBuffer agent 이름과 매핑.
- **db.py** — 스키마 생성, runs/analyst_progress CRUD. 트랜잭션 안전.
- **parser.py** — `::WEBUI::` 한 줄 → 이벤트 dict. base64 디코드. 부수효과 없음.
- **_runner_entry.py** — `TradingAgentsGraph.propagate()` 호출, 단계별 `::WEBUI::` emit. subprocess 안에서만 실행.
- **runner.py** — `Popen` 생성, stdout 라인 stream, parser 통과 후 db 업데이트. `is_alive(pid)`, `cancel()`.
- **views/*.py** — Streamlit 컴포넌트. 입력 검증 + 렌더링. db.py와 search 헬퍼만 의존.
- **app.py** — `st.set_page_config`, sidebar/main 배치, polling 루프 (`st.rerun`).

---

## Task 0: 스캐폴딩 — 디렉토리·의존성·ANALYSTS 상수

**Files:**
- Create: `webui/__init__.py`
- Create: `webui/ANALYSTS.py`
- Create: `webui/views/__init__.py`
- Modify: `pyproject.toml` (dependencies 섹션)

- [ ] **Step 1: webui 디렉토리·빈 init 생성**

```bash
mkdir -p webui/views tests
```

`webui/__init__.py`:
```python
"""TradingAgents 웹 UI 패키지. Streamlit 진입점은 webui/app.py."""
```

`webui/views/__init__.py`:
```python
```

- [ ] **Step 2: ANALYSTS.py 작성 (no test needed — pure constants)**

`webui/ANALYSTS.py`:
```python
"""웹 UI 진행 체크리스트 단계 정의.

CLI의 MessageBuffer.ANALYST_MAPPING / FIXED_AGENTS 와 일관되도록 매핑.
spec §3 의 8단계 체크리스트를 표현한다.
"""
from __future__ import annotations
from typing import TypedDict


class Stage(TypedDict):
    key: str            # 내부 식별자 (DB analyst 컬럼에 저장)
    label: str          # UI 표시 라벨 (한국어 가능)
    agent: str          # CLI MessageBuffer agent 이름 (완료 판정 기준)


# spec §3 체크리스트 8단계. 순서가 UI 표시 순서.
STAGES: list[Stage] = [
    {"key": "market",        "label": "Market",          "agent": "Market Analyst"},
    {"key": "social",        "label": "Sentiment",       "agent": "Sentiment Analyst"},
    {"key": "news",          "label": "News",            "agent": "News Analyst"},
    {"key": "fundamentals",  "label": "Fundamentals",    "agent": "Fundamentals Analyst"},
    {"key": "research",      "label": "Bull/Bear Debate","agent": "Research Manager"},
    {"key": "trader",        "label": "Trader",          "agent": "Trader"},
    {"key": "risk",          "label": "Risk Team",       "agent": "Conservative Analyst"},
    {"key": "manager",       "label": "Portfolio Manager","agent": "Portfolio Manager"},
]

STAGE_KEYS: list[str] = [s["key"] for s in STAGES]
STAGE_BY_KEY: dict[str, Stage] = {s["key"]: s for s in STAGES}
STAGE_BY_AGENT: dict[str, Stage] = {s["agent"]: s for s in STAGES}

# CLI report_sections → STAGE key 매핑 (report_chunk emit 시 사용)
REPORT_SECTION_TO_STAGE: dict[str, str] = {
    "market_report":          "market",
    "sentiment_report":       "social",
    "news_report":            "news",
    "fundamentals_report":    "fundamentals",
    "investment_plan":        "research",
    "trader_investment_plan": "trader",
    "final_trade_decision":   "manager",
}
```

- [ ] **Step 3: pyproject.toml에 streamlit + plotly 추가**

`pyproject.toml`의 `dependencies = [...]` 배열에 두 줄 추가 (기존 finance-datareader, pykrx 뒤):
```toml
    "streamlit>=1.40.0",
    "plotly>=5.24.0",
```

- [ ] **Step 4: 의존성 동기화 + 임포트 확인**

```bash
uv sync
uv run python -c "import streamlit, plotly; print(streamlit.__version__, plotly.__version__)"
```

Expected: 두 버전 출력 (예: `1.40.x 5.24.x`).

- [ ] **Step 5: ANALYSTS 임포트 sanity check**

```bash
uv run python -c "from webui.ANALYSTS import STAGES, STAGE_BY_AGENT; print(len(STAGES), STAGE_BY_AGENT['Trader']['label'])"
```
Expected: `8 Trader`.

- [ ] **Step 6: Commit**

```bash
git add webui/__init__.py webui/ANALYSTS.py webui/views/__init__.py pyproject.toml uv.lock
git commit -m "feat(webui): scaffold package + STAGES constant + streamlit/plotly deps"
```

---

## Task 1: `db.py` — SQLite CRUD (TDD)

**Files:**
- Create: `webui/db.py`
- Test: `tests/test_webui_db.py`

스키마는 spec §4.1을 따른다. 모든 함수는 `db_path` 인자로 SQLite 파일 경로를 받아 테스트 격리 가능.

- [ ] **Step 1: 실패 테스트 작성 — 스키마 + create_run**

`tests/test_webui_db.py`:
```python
"""webui.db: SQLite 히스토리/진행 상태 CRUD 테스트.

테스트는 임시 파일 DB 사용 (in-memory는 connection별 격리되어 트랜잭션 테스트 곤란).
"""
import os
import sqlite3
import tempfile
import unittest
from datetime import datetime

from webui import db


class DbInitTests(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.mkdtemp()
        self.db_path = os.path.join(self.tmpdir, "webui.sqlite3")

    def tearDown(self):
        import shutil
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def test_init_db_creates_tables(self):
        db.init_db(self.db_path)
        with sqlite3.connect(self.db_path) as conn:
            tables = {r[0] for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            )}
        self.assertIn("runs", tables)
        self.assertIn("analyst_progress", tables)

    def test_init_db_idempotent(self):
        db.init_db(self.db_path)
        db.init_db(self.db_path)  # second call must not error

    def test_create_run_inserts_row(self):
        db.init_db(self.db_path)
        db.create_run(
            self.db_path,
            run_id="abc",
            ticker="178320",
            trade_date="2026-05-21",
            llm_provider="anthropic",
            deep_llm="claude-sonnet-4-6",
            quick_llm="claude-haiku-4-5-20251001",
        )
        run = db.get_run(self.db_path, "abc")
        self.assertEqual(run["ticker"], "178320")
        self.assertEqual(run["status"], "running")
        self.assertEqual(run["trade_date"], "2026-05-21")


if __name__ == "__main__":
    unittest.main()
```

- [ ] **Step 2: Run test to verify it fails**

```bash
uv run pytest tests/test_webui_db.py -v
```
Expected: FAIL — `ModuleNotFoundError: No module named 'webui.db'`.

- [ ] **Step 3: Minimal db.py — schema + init + create_run + get_run**

`webui/db.py`:
```python
"""SQLite 기반 분석 히스토리 + 진행 상태 저장소.

스키마는 spec §4.1. 모든 함수는 db_path 인자로 경로를 받는다 (싱글톤 X) —
테스트 격리 및 멀티 인스턴스 안전.
"""
from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from datetime import datetime
from typing import Any, Iterator, Optional


_SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
  run_id           TEXT PRIMARY KEY,
  ticker           TEXT NOT NULL,
  trade_date       TEXT NOT NULL,
  status           TEXT NOT NULL,
  pid              INTEGER,
  llm_provider     TEXT,
  deep_llm         TEXT,
  quick_llm        TEXT,
  started_at       TEXT NOT NULL,
  finished_at      TEXT,
  final_action     TEXT,
  final_reasoning  TEXT,
  stop_loss        REAL,
  position_sizing  TEXT,
  error_message    TEXT
);

CREATE TABLE IF NOT EXISTS analyst_progress (
  run_id           TEXT NOT NULL,
  analyst          TEXT NOT NULL,
  status           TEXT NOT NULL,
  report           TEXT,
  updated_at       TEXT NOT NULL,
  PRIMARY KEY (run_id, analyst),
  FOREIGN KEY (run_id) REFERENCES runs(run_id)
);

CREATE INDEX IF NOT EXISTS idx_runs_started_at ON runs(started_at DESC);
"""


@contextmanager
def _conn(db_path: str) -> Iterator[sqlite3.Connection]:
    conn = sqlite3.connect(db_path, timeout=10.0, isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    try:
        yield conn
    finally:
        conn.close()


def init_db(db_path: str) -> None:
    with _conn(db_path) as c:
        c.executescript(_SCHEMA)


def _now() -> str:
    return datetime.utcnow().isoformat(timespec="seconds")


def create_run(
    db_path: str,
    *,
    run_id: str,
    ticker: str,
    trade_date: str,
    llm_provider: str | None = None,
    deep_llm: str | None = None,
    quick_llm: str | None = None,
) -> None:
    with _conn(db_path) as c:
        c.execute(
            """
            INSERT INTO runs(run_id, ticker, trade_date, status,
                             llm_provider, deep_llm, quick_llm, started_at)
            VALUES (?, ?, ?, 'running', ?, ?, ?, ?)
            """,
            (run_id, ticker, trade_date, llm_provider, deep_llm, quick_llm, _now()),
        )


def get_run(db_path: str, run_id: str) -> Optional[dict[str, Any]]:
    with _conn(db_path) as c:
        row = c.execute("SELECT * FROM runs WHERE run_id = ?", (run_id,)).fetchone()
    return dict(row) if row else None
```

- [ ] **Step 4: Run test to verify PASS**

```bash
uv run pytest tests/test_webui_db.py -v
```
Expected: 3 passed.

- [ ] **Step 5: 추가 실패 테스트 — update_run, append_report, list_runs, set_pid**

`tests/test_webui_db.py`에 추가:
```python
class DbWriteReadTests(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.mkdtemp()
        self.db_path = os.path.join(self.tmpdir, "webui.sqlite3")
        db.init_db(self.db_path)
        db.create_run(
            self.db_path, run_id="r1", ticker="005930", trade_date="2026-05-21"
        )

    def tearDown(self):
        import shutil
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def test_set_pid(self):
        db.set_pid(self.db_path, "r1", 12345)
        self.assertEqual(db.get_run(self.db_path, "r1")["pid"], 12345)

    def test_update_analyst_pending_to_done(self):
        db.upsert_analyst(self.db_path, "r1", "market", "running")
        db.upsert_analyst(self.db_path, "r1", "market", "done", report="## Market\n...")
        prog = db.get_analysts(self.db_path, "r1")
        self.assertEqual(prog["market"]["status"], "done")
        self.assertIn("Market", prog["market"]["report"])

    def test_finish_run_completed(self):
        db.finish_run(
            self.db_path, "r1",
            status="completed",
            final_action="SELL",
            final_reasoning="overvalued",
            stop_loss=72000.0,
            position_sizing="3% trim",
        )
        run = db.get_run(self.db_path, "r1")
        self.assertEqual(run["status"], "completed")
        self.assertEqual(run["final_action"], "SELL")
        self.assertEqual(run["stop_loss"], 72000.0)
        self.assertIsNotNone(run["finished_at"])

    def test_finish_run_failed_with_error(self):
        db.finish_run(self.db_path, "r1", status="failed", error_message="LLM rate limit")
        run = db.get_run(self.db_path, "r1")
        self.assertEqual(run["status"], "failed")
        self.assertEqual(run["error_message"], "LLM rate limit")

    def test_list_runs_desc_by_started_at(self):
        db.create_run(self.db_path, run_id="r2", ticker="000660", trade_date="2026-05-20")
        runs = db.list_runs(self.db_path, limit=10)
        self.assertEqual(len(runs), 2)
        self.assertEqual(runs[0]["run_id"], "r2")  # 더 최근

    def test_list_runs_limit(self):
        for i in range(5):
            db.create_run(self.db_path, run_id=f"x{i}", ticker="X", trade_date="2026-01-01")
        self.assertEqual(len(db.list_runs(self.db_path, limit=3)), 3)
```

- [ ] **Step 6: Run — verify FAIL on new tests**

```bash
uv run pytest tests/test_webui_db.py -v
```
Expected: 3 pass + 6 fail (new functions missing).

- [ ] **Step 7: db.py 확장 — set_pid, upsert_analyst, get_analysts, finish_run, list_runs**

`webui/db.py` 끝에 추가:
```python
def set_pid(db_path: str, run_id: str, pid: int) -> None:
    with _conn(db_path) as c:
        c.execute("UPDATE runs SET pid = ? WHERE run_id = ?", (pid, run_id))


def upsert_analyst(
    db_path: str,
    run_id: str,
    analyst: str,
    status: str,
    *,
    report: str | None = None,
) -> None:
    """status: pending | running | done. report는 None이면 기존 값 유지."""
    with _conn(db_path) as c:
        if report is None:
            c.execute(
                """
                INSERT INTO analyst_progress(run_id, analyst, status, report, updated_at)
                VALUES (?, ?, ?, NULL, ?)
                ON CONFLICT(run_id, analyst) DO UPDATE SET
                  status = excluded.status,
                  updated_at = excluded.updated_at
                """,
                (run_id, analyst, status, _now()),
            )
        else:
            c.execute(
                """
                INSERT INTO analyst_progress(run_id, analyst, status, report, updated_at)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(run_id, analyst) DO UPDATE SET
                  status = excluded.status,
                  report = excluded.report,
                  updated_at = excluded.updated_at
                """,
                (run_id, analyst, status, report, _now()),
            )


def get_analysts(db_path: str, run_id: str) -> dict[str, dict[str, Any]]:
    with _conn(db_path) as c:
        rows = c.execute(
            "SELECT analyst, status, report, updated_at FROM analyst_progress WHERE run_id = ?",
            (run_id,),
        ).fetchall()
    return {r["analyst"]: dict(r) for r in rows}


def finish_run(
    db_path: str,
    run_id: str,
    *,
    status: str,
    final_action: str | None = None,
    final_reasoning: str | None = None,
    stop_loss: float | None = None,
    position_sizing: str | None = None,
    error_message: str | None = None,
) -> None:
    with _conn(db_path) as c:
        c.execute(
            """
            UPDATE runs SET
              status = ?, finished_at = ?,
              final_action = ?, final_reasoning = ?,
              stop_loss = ?, position_sizing = ?,
              error_message = ?
            WHERE run_id = ?
            """,
            (status, _now(), final_action, final_reasoning,
             stop_loss, position_sizing, error_message, run_id),
        )


def list_runs(db_path: str, *, limit: int = 50) -> list[dict[str, Any]]:
    with _conn(db_path) as c:
        rows = c.execute(
            "SELECT * FROM runs ORDER BY started_at DESC LIMIT ?", (limit,)
        ).fetchall()
    return [dict(r) for r in rows]
```

- [ ] **Step 8: Run — verify all PASS**

```bash
uv run pytest tests/test_webui_db.py -v
```
Expected: 9 passed.

- [ ] **Step 9: Commit**

```bash
git add webui/db.py tests/test_webui_db.py
git commit -m "feat(webui): SQLite history/progress store with CRUD"
```

---

## Task 2: `parser.py` — `::WEBUI::` stdout 파싱 (TDD)

**Files:**
- Create: `webui/parser.py`
- Test: `tests/test_webui_parser.py`

프로토콜 (spec §4.2):
```
::WEBUI::analyst_start::<stage_key>
::WEBUI::analyst_done::<stage_key>
::WEBUI::report_chunk::<stage_key>::<base64 utf-8 text>
::WEBUI::final::<BUY|HOLD|SELL>::<base64 reasoning>::<stop_loss or empty>::<base64 position_sizing>
::WEBUI::error::<base64 message>
```

- [ ] **Step 1: 실패 테스트 작성**

`tests/test_webui_parser.py`:
```python
"""webui.parser: ::WEBUI:: stdout 라인 → 이벤트 dict 변환 테스트."""
import base64
import unittest

from webui import parser


def _b64(s: str) -> str:
    return base64.b64encode(s.encode("utf-8")).decode("ascii")


class ParserTests(unittest.TestCase):
    def test_non_protocol_line_returns_none(self):
        self.assertIsNone(parser.parse_line("그냥 로그 한 줄"))
        self.assertIsNone(parser.parse_line(""))
        self.assertIsNone(parser.parse_line("INFO: starting graph..."))

    def test_analyst_start(self):
        ev = parser.parse_line("::WEBUI::analyst_start::market")
        self.assertEqual(ev, {"event": "analyst_start", "stage": "market"})

    def test_analyst_done(self):
        ev = parser.parse_line("::WEBUI::analyst_done::fundamentals")
        self.assertEqual(ev, {"event": "analyst_done", "stage": "fundamentals"})

    def test_report_chunk_base64_decoded(self):
        line = f"::WEBUI::report_chunk::market::{_b64('## 분석\n가격 상승')}"
        ev = parser.parse_line(line)
        self.assertEqual(ev["event"], "report_chunk")
        self.assertEqual(ev["stage"], "market")
        self.assertEqual(ev["text"], "## 분석\n가격 상승")

    def test_final_decision_sell(self):
        line = (
            f"::WEBUI::final::SELL::{_b64('과대평가')}::68000::{_b64('3% trim')}"
        )
        ev = parser.parse_line(line)
        self.assertEqual(ev["event"], "final")
        self.assertEqual(ev["action"], "SELL")
        self.assertEqual(ev["reasoning"], "과대평가")
        self.assertEqual(ev["stop_loss"], 68000.0)
        self.assertEqual(ev["position_sizing"], "3% trim")

    def test_final_decision_empty_stop_loss(self):
        line = f"::WEBUI::final::HOLD::{_b64('관망')}::::{_b64('유지')}"
        ev = parser.parse_line(line)
        self.assertEqual(ev["action"], "HOLD")
        self.assertIsNone(ev["stop_loss"])

    def test_error_event(self):
        line = f"::WEBUI::error::{_b64('LLM rate limit')}"
        ev = parser.parse_line(line)
        self.assertEqual(ev, {"event": "error", "message": "LLM rate limit"})

    def test_malformed_protocol_returns_none(self):
        # event 이름은 맞지만 필드 부족
        self.assertIsNone(parser.parse_line("::WEBUI::analyst_start"))
        # 알 수 없는 event
        self.assertIsNone(parser.parse_line("::WEBUI::wat::market"))


class EncoderTests(unittest.TestCase):
    def test_emit_analyst_start(self):
        self.assertEqual(parser.emit_analyst_start("market"),
                         "::WEBUI::analyst_start::market")

    def test_emit_report_chunk_roundtrip(self):
        emitted = parser.emit_report_chunk("news", "한국어 본문\n두 번째 줄")
        decoded = parser.parse_line(emitted)
        self.assertEqual(decoded, {"event": "report_chunk", "stage": "news",
                                   "text": "한국어 본문\n두 번째 줄"})

    def test_emit_final_roundtrip(self):
        emitted = parser.emit_final(
            action="BUY", reasoning="이유", stop_loss=70000.0,
            position_sizing="full",
        )
        decoded = parser.parse_line(emitted)
        self.assertEqual(decoded["action"], "BUY")
        self.assertEqual(decoded["stop_loss"], 70000.0)
        self.assertEqual(decoded["position_sizing"], "full")

    def test_emit_final_no_stop_loss(self):
        emitted = parser.emit_final(
            action="HOLD", reasoning="관망", stop_loss=None, position_sizing="유지"
        )
        decoded = parser.parse_line(emitted)
        self.assertIsNone(decoded["stop_loss"])


if __name__ == "__main__":
    unittest.main()
```

- [ ] **Step 2: Run — verify FAIL**

```bash
uv run pytest tests/test_webui_parser.py -v
```
Expected: ModuleNotFoundError.

- [ ] **Step 3: parser.py 구현**

`webui/parser.py`:
```python
"""subprocess stdout ↔ 이벤트 dict 변환기.

프로토콜 (spec §4.2): `::WEBUI::<event>::<args>` 라인을 파싱.
emit_* 함수는 _runner_entry.py 에서 사용된다.
"""
from __future__ import annotations

import base64
from typing import Any, Optional

_PREFIX = "::WEBUI::"


def _b64encode(s: str) -> str:
    return base64.b64encode(s.encode("utf-8")).decode("ascii")


def _b64decode(s: str) -> str:
    return base64.b64decode(s.encode("ascii")).decode("utf-8")


def parse_line(line: str) -> Optional[dict[str, Any]]:
    """파싱 가능한 라인은 dict, 아니면 None."""
    if not line.startswith(_PREFIX):
        return None
    parts = line[len(_PREFIX):].split("::")
    if not parts:
        return None
    event = parts[0]
    try:
        if event in ("analyst_start", "analyst_done") and len(parts) == 2:
            return {"event": event, "stage": parts[1]}
        if event == "report_chunk" and len(parts) == 3:
            return {"event": event, "stage": parts[1], "text": _b64decode(parts[2])}
        if event == "final" and len(parts) == 5:
            stop_loss_raw = parts[3]
            stop_loss = float(stop_loss_raw) if stop_loss_raw else None
            return {
                "event": "final",
                "action": parts[1],
                "reasoning": _b64decode(parts[2]),
                "stop_loss": stop_loss,
                "position_sizing": _b64decode(parts[4]),
            }
        if event == "error" and len(parts) == 2:
            return {"event": "error", "message": _b64decode(parts[1])}
    except (ValueError, base64.binascii.Error):
        return None
    return None


def emit_analyst_start(stage: str) -> str:
    return f"{_PREFIX}analyst_start::{stage}"


def emit_analyst_done(stage: str) -> str:
    return f"{_PREFIX}analyst_done::{stage}"


def emit_report_chunk(stage: str, text: str) -> str:
    return f"{_PREFIX}report_chunk::{stage}::{_b64encode(text)}"


def emit_final(
    *,
    action: str,
    reasoning: str,
    stop_loss: float | None,
    position_sizing: str,
) -> str:
    sl = "" if stop_loss is None else str(stop_loss)
    return (
        f"{_PREFIX}final::{action}::{_b64encode(reasoning)}::{sl}"
        f"::{_b64encode(position_sizing)}"
    )


def emit_error(message: str) -> str:
    return f"{_PREFIX}error::{_b64encode(message)}"
```

- [ ] **Step 4: Run — verify all PASS**

```bash
uv run pytest tests/test_webui_parser.py -v
```
Expected: 12 passed.

- [ ] **Step 5: Commit**

```bash
git add webui/parser.py tests/test_webui_parser.py
git commit -m "feat(webui): ::WEBUI:: stdout protocol parser + emitters"
```

---

## Task 3: `_runner_entry.py` — propagate + 이벤트 emit

**Files:**
- Create: `webui/_runner_entry.py`
- Test: `tests/test_webui_runner_entry.py`

핵심: `TradingAgentsGraph.propagate(ticker, trade_date)` 호출. 단계 진행을 stdout으로 emit. 직접 테스트 어렵기 때문에 **graph propagate를 모킹**하는 fake hook을 둔다.

- [ ] **Step 1: 실패 테스트 작성 (모킹 기반)**

`tests/test_webui_runner_entry.py`:
```python
"""_runner_entry: TradingAgentsGraph 통합 emit 테스트.

graph.propagate를 모킹해서 emit 패턴 검증.
"""
import io
import unittest
from unittest.mock import patch, MagicMock

from webui import _runner_entry, parser


class RunnerEntryEmitTests(unittest.TestCase):
    def test_run_emits_stage_lifecycle_and_final(self):
        # propagate는 (state, decision) 튜플 반환 (graph contract)
        fake_state = {
            "market_report": "## Market\n상승 추세",
            "sentiment_report": "## Sentiment\n중립",
            "news_report": "## News\n특이사항 없음",
            "fundamentals_report": "## Fundamentals\n적자 전환",
            "investment_plan": "## Plan\nBear 우세",
            "trader_investment_plan": "## Trader\n매도",
            "final_trade_decision": (
                "## Decision\n**FINAL TRANSACTION PROPOSAL: SELL**\n"
                "Stop loss: 68000\nPosition: 3% trim"
            ),
        }
        fake_graph = MagicMock()
        fake_graph.propagate.return_value = (fake_state, "SELL")

        buf = io.StringIO()
        with patch.object(_runner_entry, "_build_graph", return_value=fake_graph), \
             patch("sys.stdout", buf):
            rc = _runner_entry.run(ticker="178320", trade_date="2026-05-21")

        self.assertEqual(rc, 0)
        lines = buf.getvalue().strip().splitlines()
        events = [parser.parse_line(ln) for ln in lines if parser.parse_line(ln)]

        # 4개 분석가 start/done + research/trader/manager done + final
        start_stages = [e["stage"] for e in events if e["event"] == "analyst_start"]
        done_stages = [e["stage"] for e in events if e["event"] == "analyst_done"]
        self.assertEqual(start_stages[:4], ["market", "social", "news", "fundamentals"])
        self.assertIn("market", done_stages)
        self.assertIn("manager", done_stages)

        finals = [e for e in events if e["event"] == "final"]
        self.assertEqual(len(finals), 1)
        self.assertEqual(finals[0]["action"], "SELL")

    def test_run_emits_error_on_propagate_exception(self):
        fake_graph = MagicMock()
        fake_graph.propagate.side_effect = RuntimeError("LLM 인증 실패")

        buf = io.StringIO()
        with patch.object(_runner_entry, "_build_graph", return_value=fake_graph), \
             patch("sys.stdout", buf):
            rc = _runner_entry.run(ticker="X", trade_date="2026-05-21")

        self.assertEqual(rc, 1)
        events = [parser.parse_line(ln) for ln in buf.getvalue().splitlines()
                  if parser.parse_line(ln)]
        errors = [e for e in events if e["event"] == "error"]
        self.assertEqual(len(errors), 1)
        self.assertIn("LLM 인증 실패", errors[0]["message"])


class FinalDecisionExtractTests(unittest.TestCase):
    def test_extract_final_action_sell(self):
        text = (
            "Some preamble.\n"
            "**FINAL TRANSACTION PROPOSAL: SELL**\n"
            "Stop loss: 68000\n"
            "Position sizing: 3% trim, switch to KS200 ETF"
        )
        out = _runner_entry._extract_final(text)
        self.assertEqual(out["action"], "SELL")
        self.assertEqual(out["stop_loss"], 68000.0)
        self.assertIn("3% trim", out["position_sizing"])

    def test_extract_final_action_hold_no_stop_loss(self):
        text = "**FINAL TRANSACTION PROPOSAL: HOLD**\n관망."
        out = _runner_entry._extract_final(text)
        self.assertEqual(out["action"], "HOLD")
        self.assertIsNone(out["stop_loss"])

    def test_extract_unknown_defaults_hold(self):
        out = _runner_entry._extract_final("아무 결정도 명시 안 함")
        self.assertEqual(out["action"], "HOLD")


if __name__ == "__main__":
    unittest.main()
```

- [ ] **Step 2: Run — verify FAIL**

```bash
uv run pytest tests/test_webui_runner_entry.py -v
```
Expected: ModuleNotFoundError on `webui._runner_entry`.

- [ ] **Step 3: _runner_entry.py 구현**

`webui/_runner_entry.py`:
```python
"""subprocess 진입점.

사용: python -X utf8 webui/_runner_entry.py <ticker> <trade_date>
stdout 으로 ::WEBUI:: 이벤트만 emit, 그 외 로그는 stderr.
"""
from __future__ import annotations

import re
import sys
import traceback
from typing import Any

from webui import parser
from webui.ANALYSTS import STAGES, REPORT_SECTION_TO_STAGE


def _build_graph():
    """별도 함수로 분리 — 테스트에서 patch 가능."""
    from tradingagents.graph.trading_graph import TradingAgentsGraph
    return TradingAgentsGraph()


_ACTION_RE = re.compile(
    r"\*\*FINAL TRANSACTION PROPOSAL:\s*(BUY|HOLD|SELL)\s*\*\*",
    re.IGNORECASE,
)
_STOP_LOSS_RE = re.compile(r"Stop[\- ]?loss[:\s]+([0-9][\d,]*\.?\d*)", re.IGNORECASE)
_POSITION_RE = re.compile(r"Position(?:\s*sizing)?[:\s]+([^\n]+)", re.IGNORECASE)


def _extract_final(decision_text: str) -> dict[str, Any]:
    m_act = _ACTION_RE.search(decision_text)
    action = m_act.group(1).upper() if m_act else "HOLD"

    m_sl = _STOP_LOSS_RE.search(decision_text)
    stop_loss: float | None = None
    if m_sl:
        try:
            stop_loss = float(m_sl.group(1).replace(",", ""))
        except ValueError:
            stop_loss = None

    m_pos = _POSITION_RE.search(decision_text)
    position_sizing = m_pos.group(1).strip() if m_pos else ""

    return {"action": action, "stop_loss": stop_loss, "position_sizing": position_sizing}


def _emit(line: str) -> None:
    print(line, flush=True)


def run(*, ticker: str, trade_date: str) -> int:
    """propagate 실행 + 이벤트 emit. 성공 0, 실패 1."""
    try:
        # 4 selectable analysts 모두 emit start (CLI 기본값과 일치)
        for stage in ["market", "social", "news", "fundamentals"]:
            _emit(parser.emit_analyst_start(stage))

        graph = _build_graph()
        state, _decision_str = graph.propagate(ticker, trade_date)

        # report 별로 stage 매핑하여 chunk + done emit
        for section, stage in REPORT_SECTION_TO_STAGE.items():
            content = state.get(section) if isinstance(state, dict) else None
            if content:
                _emit(parser.emit_report_chunk(stage, str(content)))
                _emit(parser.emit_analyst_done(stage))

        # 나머지 stage (research/trader 등) 가 위에서 done이 안 됐을 경우 보강
        all_keys = [s["key"] for s in STAGES]
        emitted_done = {sec_stage for sec_stage in REPORT_SECTION_TO_STAGE.values()
                        if state.get(_section_for_stage(sec_stage))}
        for k in all_keys:
            if k not in emitted_done:
                _emit(parser.emit_analyst_done(k))  # 빈 단계라도 닫아준다

        # 최종 결정 추출
        final_text = state.get("final_trade_decision", "") if isinstance(state, dict) else ""
        final = _extract_final(str(final_text))
        _emit(parser.emit_final(
            action=final["action"],
            reasoning=str(final_text),
            stop_loss=final["stop_loss"],
            position_sizing=final["position_sizing"],
        ))
        return 0
    except Exception as e:
        msg = f"{type(e).__name__}: {e}\n{traceback.format_exc()}"
        _emit(parser.emit_error(msg))
        return 1


def _section_for_stage(stage: str) -> str:
    for section, st in REPORT_SECTION_TO_STAGE.items():
        if st == stage:
            return section
    return ""


def main() -> int:
    if len(sys.argv) < 3:
        _emit(parser.emit_error("usage: _runner_entry.py <ticker> <trade_date>"))
        return 2
    return run(ticker=sys.argv[1], trade_date=sys.argv[2])


if __name__ == "__main__":
    sys.exit(main())
```

- [ ] **Step 4: Run — verify PASS**

```bash
uv run pytest tests/test_webui_runner_entry.py -v
```
Expected: 5 passed.

- [ ] **Step 5: Commit**

```bash
git add webui/_runner_entry.py tests/test_webui_runner_entry.py
git commit -m "feat(webui): subprocess entry — propagate + ::WEBUI:: event emission"
```

---

## Task 4: `runner.py` — subprocess wrapper + DB 업데이트

**Files:**
- Create: `webui/runner.py`
- Test: `tests/test_webui_runner.py`

`start()` 는 Popen 만들고 PID를 DB에 기록. 별도 스레드가 stdout을 읽어 parser → db.upsert_analyst / finish_run.

- [ ] **Step 1: 실패 테스트 작성 (fake subprocess)**

`tests/test_webui_runner.py`:
```python
"""runner: Popen wrapper + DB 통합 테스트.

실제 Popen 대신 io.StringIO 기반 fake process 주입.
"""
import os
import tempfile
import threading
import time
import unittest
from io import StringIO
from unittest.mock import patch, MagicMock

from webui import db, parser, runner


def _b64ev(text: str) -> str:
    return parser.emit_report_chunk("market", text)


class FakeProc:
    """subprocess.Popen 흉내."""
    def __init__(self, lines: list[str], returncode: int = 0):
        self._lines = list(lines)
        self.stdout = StringIO("\n".join(self._lines) + "\n")
        self.stderr = StringIO("")
        self.pid = 99999
        self.returncode = None
        self._rc = returncode

    def wait(self, timeout=None):
        self.returncode = self._rc
        return self._rc

    def terminate(self):
        self.returncode = -15

    def poll(self):
        return self.returncode


class RunnerStartTests(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.mkdtemp()
        self.db_path = os.path.join(self.tmpdir, "webui.sqlite3")
        db.init_db(self.db_path)

    def tearDown(self):
        import shutil
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def test_start_inserts_run_and_pid(self):
        fake = FakeProc([parser.emit_analyst_start("market"),
                         parser.emit_analyst_done("market"),
                         parser.emit_final(action="HOLD", reasoning="r",
                                           stop_loss=None, position_sizing="")])
        with patch.object(runner, "_spawn", return_value=fake):
            handle = runner.start(self.db_path, run_id="r1",
                                  ticker="005930", trade_date="2026-05-21")
            handle.join(timeout=5)

        run = db.get_run(self.db_path, "r1")
        self.assertEqual(run["pid"], 99999)
        self.assertEqual(run["status"], "completed")
        self.assertEqual(run["final_action"], "HOLD")

        analysts = db.get_analysts(self.db_path, "r1")
        self.assertEqual(analysts["market"]["status"], "done")

    def test_start_failed_on_error_event(self):
        fake = FakeProc([parser.emit_error("LLM 키 누락")], returncode=1)
        with patch.object(runner, "_spawn", return_value=fake):
            handle = runner.start(self.db_path, run_id="r2",
                                  ticker="X", trade_date="2026-05-21")
            handle.join(timeout=5)

        run = db.get_run(self.db_path, "r2")
        self.assertEqual(run["status"], "failed")
        self.assertIn("LLM 키 누락", run["error_message"])

    def test_report_chunk_is_persisted(self):
        fake = FakeProc([
            parser.emit_analyst_start("market"),
            parser.emit_report_chunk("market", "## Market\n분석 본문"),
            parser.emit_analyst_done("market"),
            parser.emit_final(action="BUY", reasoning="r",
                              stop_loss=70000.0, position_sizing="full"),
        ])
        with patch.object(runner, "_spawn", return_value=fake):
            h = runner.start(self.db_path, run_id="r3",
                             ticker="X", trade_date="2026-05-21")
            h.join(timeout=5)

        analysts = db.get_analysts(self.db_path, "r3")
        self.assertIn("분석 본문", analysts["market"]["report"])
        run = db.get_run(self.db_path, "r3")
        self.assertEqual(run["final_action"], "BUY")
        self.assertEqual(run["stop_loss"], 70000.0)


class RunnerCancelTests(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.mkdtemp()
        self.db_path = os.path.join(self.tmpdir, "webui.sqlite3")
        db.init_db(self.db_path)
        db.create_run(self.db_path, run_id="r1", ticker="X", trade_date="2026-05-21")
        db.set_pid(self.db_path, "r1", 99999)

    def tearDown(self):
        import shutil
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def test_cancel_calls_terminate_on_alive_pid(self):
        with patch("webui.runner._kill_pid") as kill, \
             patch("webui.runner._is_alive", return_value=True):
            runner.cancel(self.db_path, "r1")
            kill.assert_called_once_with(99999)
        run = db.get_run(self.db_path, "r1")
        self.assertEqual(run["status"], "cancelled")

    def test_cancel_dead_pid_marks_failed_if_running(self):
        with patch("webui.runner._is_alive", return_value=False):
            runner.cancel(self.db_path, "r1")
        run = db.get_run(self.db_path, "r1")
        self.assertEqual(run["status"], "cancelled")


if __name__ == "__main__":
    unittest.main()
```

- [ ] **Step 2: Run — verify FAIL**

```bash
uv run pytest tests/test_webui_runner.py -v
```
Expected: ImportError.

- [ ] **Step 3: runner.py 구현**

`webui/runner.py`:
```python
"""subprocess wrapper.

start(): Popen 으로 _runner_entry.py 실행. 백그라운드 스레드가 stdout 파싱
       → db 업데이트. 메인 스레드는 즉시 반환 (Streamlit polling).
cancel(): PID 종료 시도 + DB status=cancelled.
"""
from __future__ import annotations

import os
import signal
import subprocess
import sys
import threading
from typing import Any

from webui import db, parser


def _spawn(ticker: str, trade_date: str) -> subprocess.Popen:
    """별도 함수 — 테스트에서 patch."""
    project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    env_file = os.path.join(project_root, ".env")
    cmd = ["uv", "run"]
    if os.path.exists(env_file):
        cmd += ["--env-file", env_file]
    cmd += ["python", "-X", "utf8", "-m", "webui._runner_entry", ticker, trade_date]
    return subprocess.Popen(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        bufsize=1,
        cwd=project_root,
    )


def _is_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    try:
        if sys.platform == "win32":
            import ctypes
            PROCESS_QUERY = 0x0400
            h = ctypes.windll.kernel32.OpenProcess(PROCESS_QUERY, False, pid)
            if not h:
                return False
            exit_code = ctypes.c_ulong()
            ctypes.windll.kernel32.GetExitCodeProcess(h, ctypes.byref(exit_code))
            ctypes.windll.kernel32.CloseHandle(h)
            return exit_code.value == 259  # STILL_ACTIVE
        os.kill(pid, 0)
        return True
    except (OSError, ProcessLookupError, PermissionError):
        return False


def _kill_pid(pid: int) -> None:
    try:
        if sys.platform == "win32":
            subprocess.run(["taskkill", "/PID", str(pid), "/F", "/T"],
                           capture_output=True, timeout=5)
        else:
            os.kill(pid, signal.SIGTERM)
    except Exception:
        pass


def _drain(db_path: str, run_id: str, proc: subprocess.Popen) -> None:
    """stdout을 끝까지 읽으며 parser → db 업데이트."""
    error_text: str | None = None
    final_emitted = False
    try:
        for raw in proc.stdout:
            line = raw.rstrip("\n")
            ev = parser.parse_line(line)
            if ev is None:
                continue
            if ev["event"] == "analyst_start":
                db.upsert_analyst(db_path, run_id, ev["stage"], "running")
            elif ev["event"] == "analyst_done":
                db.upsert_analyst(db_path, run_id, ev["stage"], "done")
            elif ev["event"] == "report_chunk":
                db.upsert_analyst(
                    db_path, run_id, ev["stage"], "running", report=ev["text"]
                )
            elif ev["event"] == "final":
                db.finish_run(
                    db_path, run_id,
                    status="completed",
                    final_action=ev["action"],
                    final_reasoning=ev["reasoning"],
                    stop_loss=ev["stop_loss"],
                    position_sizing=ev["position_sizing"],
                )
                final_emitted = True
            elif ev["event"] == "error":
                error_text = ev["message"]
        proc.wait(timeout=30)
    finally:
        # 종료 처리
        if not final_emitted:
            stderr_tail = ""
            try:
                stderr_tail = (proc.stderr.read() if proc.stderr else "") or ""
            except Exception:
                pass
            db.finish_run(
                db_path, run_id,
                status="failed",
                error_message=(error_text or stderr_tail[-500:] or "abnormal exit"),
            )


def start(db_path: str, *, run_id: str, ticker: str, trade_date: str) -> threading.Thread:
    """Popen 시작 + drain thread 시작. 메인 스레드 즉시 반환."""
    if not db.get_run(db_path, run_id):
        db.create_run(db_path, run_id=run_id, ticker=ticker, trade_date=trade_date)
    proc = _spawn(ticker, trade_date)
    db.set_pid(db_path, run_id, proc.pid)
    t = threading.Thread(target=_drain, args=(db_path, run_id, proc), daemon=True)
    t.start()
    return t


def cancel(db_path: str, run_id: str) -> None:
    row = db.get_run(db_path, run_id)
    if not row:
        return
    pid = row.get("pid") or 0
    if pid and _is_alive(pid):
        _kill_pid(pid)
    db.finish_run(db_path, run_id, status="cancelled",
                  error_message="cancelled by user")


def is_alive(db_path: str, run_id: str) -> bool:
    row = db.get_run(db_path, run_id)
    if not row or not row.get("pid"):
        return False
    return _is_alive(row["pid"])
```

- [ ] **Step 4: Run — verify PASS**

```bash
uv run pytest tests/test_webui_runner.py -v
```
Expected: 5 passed.

- [ ] **Step 5: Commit**

```bash
git add webui/runner.py tests/test_webui_runner.py
git commit -m "feat(webui): subprocess runner — Popen + drain thread + DB updates"
```

---

## Task 5: `views/sidebar.py` — 모델 선택 + 히스토리

**Files:**
- Create: `webui/views/sidebar.py`

Streamlit UI는 unit test가 어려워 **수동 smoke**. 단, `_format_history_row` 같은 순수 헬퍼는 가능하면 분리하여 테스트.

- [ ] **Step 1: 구현**

`webui/views/sidebar.py`:
```python
"""사이드바: 모델 select + 분석 히스토리 목록."""
from __future__ import annotations

import streamlit as st

from webui import db


PROVIDERS = {
    "anthropic": {
        "deep":  ["claude-opus-4-7", "claude-sonnet-4-6"],
        "quick": ["claude-haiku-4-5-20251001", "claude-sonnet-4-6"],
    },
    "openai": {
        "deep":  ["gpt-4o", "gpt-4-turbo"],
        "quick": ["gpt-4o-mini"],
    },
    "google": {
        "deep":  ["gemini-1.5-pro"],
        "quick": ["gemini-1.5-flash"],
    },
}


def _format_history_row(row: dict) -> str:
    """예: '🔴 SELL · 178320 · 2026-05-21'"""
    icon = {"completed": "🟢", "running": "⏳",
            "failed": "❗", "cancelled": "⏸"}.get(row["status"], "❓")
    action = row.get("final_action") or "—"
    return f"{icon} {action} · {row['ticker']} · {row['trade_date']}"


def render(db_path: str) -> dict:
    """사이드바 렌더 + 사용자 선택값 dict 반환."""
    st.sidebar.title("⚙️ 설정")

    provider = st.sidebar.selectbox("LLM Provider", list(PROVIDERS.keys()), index=0)
    deep = st.sidebar.selectbox("Deep LLM (분석가/Manager)", PROVIDERS[provider]["deep"])
    quick = st.sidebar.selectbox("Quick LLM (Risk/Reflection)", PROVIDERS[provider]["quick"])

    st.sidebar.divider()
    st.sidebar.subheader("📜 히스토리")

    runs = db.list_runs(db_path, limit=30)
    if not runs:
        st.sidebar.caption("아직 분석 기록이 없습니다.")
    else:
        for r in runs:
            label = _format_history_row(r)
            if st.sidebar.button(label, key=f"hist_{r['run_id']}", use_container_width=True):
                st.session_state["selected_run_id"] = r["run_id"]
                st.rerun()

    return {"provider": provider, "deep_llm": deep, "quick_llm": quick}
```

- [ ] **Step 2: smoke 임포트 체크**

```bash
uv run python -c "from webui.views import sidebar; print(sidebar._format_history_row({'status':'completed','final_action':'SELL','ticker':'178320','trade_date':'2026-05-21'}))"
```
Expected: `🟢 SELL · 178320 · 2026-05-21`.

- [ ] **Step 3: Commit**

```bash
git add webui/views/sidebar.py
git commit -m "feat(webui): sidebar view — model select + history list"
```

---

## Task 6: `views/search.py` — 종목 검색·차트·기본정보

**Files:**
- Create: `webui/views/search.py`
- Test: `tests/test_webui_search.py`

이 뷰는 데이터 헬퍼(`_load_ticker_info`, `_make_candlestick`)와 Streamlit 렌더 부분이 분리되어야 헬퍼만 unit test 가능.

- [ ] **Step 1: 실패 테스트 작성**

`tests/test_webui_search.py`:
```python
"""views/search: 종목 정보 조회·차트 헬퍼 테스트.

FDR / DART / pykrx 호출은 모킹.
"""
import unittest
from unittest.mock import patch, MagicMock
import pandas as pd

from webui.views import search


class TickerNormalizationTests(unittest.TestCase):
    def test_pure_numeric_passthrough(self):
        # normalize_kr_ticker는 이미 _common 에 존재하므로 그대로 검증
        self.assertEqual(search._normalize("178320"), "178320")

    def test_pad_5digit(self):
        self.assertEqual(search._normalize("5930"), "005930")

    def test_invalid_raises(self):
        with self.assertRaises(ValueError):
            search._normalize("존재하지않는종목명123")


class TickerInfoTests(unittest.TestCase):
    def test_load_ticker_info_combines_price_and_overview(self):
        df = pd.DataFrame(
            {"Open": [100], "High": [110], "Low": [95], "Close": [105], "Volume": [1000]},
            index=pd.to_datetime(["2026-05-21"]),
        )
        with patch.object(search, "_load_price_df", return_value=df), \
             patch.object(search, "_load_overview", return_value={"name": "삼성전자", "market": "KOSPI", "marketcap": 500e12}):
            info = search.load_ticker_info("005930")
        self.assertEqual(info["name"], "삼성전자")
        self.assertEqual(info["last_close"], 105)
        self.assertEqual(len(info["price_df"]), 1)

    def test_load_ticker_info_handles_empty_price(self):
        with patch.object(search, "_load_price_df", return_value=pd.DataFrame()), \
             patch.object(search, "_load_overview", return_value={"name": "Unknown"}):
            info = search.load_ticker_info("000000")
        self.assertIsNone(info["last_close"])


class CandlestickTests(unittest.TestCase):
    def test_make_candlestick_returns_figure(self):
        df = pd.DataFrame(
            {"Open": [1, 2], "High": [3, 4], "Low": [0, 1], "Close": [2, 3], "Volume": [10, 20]},
            index=pd.to_datetime(["2026-05-20", "2026-05-21"]),
        )
        fig = search._make_candlestick(df, ticker="005930")
        self.assertIsNotNone(fig)
        self.assertEqual(fig.data[0].type, "candlestick")


if __name__ == "__main__":
    unittest.main()
```

- [ ] **Step 2: Run — verify FAIL**

```bash
uv run pytest tests/test_webui_search.py -v
```
Expected: ModuleNotFoundError.

- [ ] **Step 3: search.py 구현**

`webui/views/search.py`:
```python
"""종목 검색·차트·기본정보 패널."""
from __future__ import annotations

from typing import Any, Optional

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from tradingagents.dataflows.korea._common import normalize_kr_ticker
from tradingagents.dataflows.korea.price import load_ohlcv_kr
from tradingagents.dataflows.korea.dart import fetch_company_overview


def _normalize(symbol: str) -> str:
    return normalize_kr_ticker(symbol)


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
        return fetch_company_overview(code) or {}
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
```

- [ ] **Step 4: Run — verify PASS**

```bash
uv run pytest tests/test_webui_search.py -v
```
Expected: 6 passed.

- [ ] **Step 5: Commit**

```bash
git add webui/views/search.py tests/test_webui_search.py
git commit -m "feat(webui): ticker search view — Plotly candlestick + DART overview"
```

---

## Task 7: `views/run_panel.py` — 실행 폼 + 진행 체크리스트

**Files:**
- Create: `webui/views/run_panel.py`

체크리스트는 `STAGES` 순회 + `db.get_analysts(run_id)` 매칭. 순수 렌더 위주.

- [ ] **Step 1: 구현**

`webui/views/run_panel.py`:
```python
"""실행 폼 + 진행 체크리스트."""
from __future__ import annotations

import uuid
from datetime import date

import streamlit as st

from webui import db, runner
from webui.ANALYSTS import STAGES


_STATUS_ICON = {"pending": "⬜", "running": "🔄", "done": "✅"}


def _render_checklist(db_path: str, run_id: str) -> None:
    progress = db.get_analysts(db_path, run_id)
    cols = st.columns(4)
    for i, stage in enumerate(STAGES):
        st_entry = progress.get(stage["key"]) or {"status": "pending"}
        icon = _STATUS_ICON.get(st_entry["status"], "⬜")
        cols[i % 4].write(f"{icon} {stage['label']}")


def render(db_path: str, *, ticker: str | None, model_cfg: dict) -> None:
    """ticker가 None이면 안내만 표시. 활성 run이 있으면 진행 표시."""
    st.subheader("🤖 분석 실행")

    if not ticker:
        st.info("위에서 먼저 종목을 검색하세요.")
        return

    active_id = st.session_state.get("active_run_id")

    # 실행 폼
    with st.form("run_form", clear_on_submit=False):
        c1, c2 = st.columns([2, 1])
        trade_date = c1.date_input(
            "기준일",
            value=date.today(),
            max_value=date.today(),  # spec §5: 미래 기준일 차단
        )
        submit = c2.form_submit_button("▶ 분석 시작",
                                       disabled=active_id is not None,
                                       use_container_width=True)
        if submit:
            run_id = uuid.uuid4().hex[:12]
            db.create_run(
                db_path, run_id=run_id, ticker=ticker,
                trade_date=trade_date.isoformat(),
                llm_provider=model_cfg["provider"],
                deep_llm=model_cfg["deep_llm"],
                quick_llm=model_cfg["quick_llm"],
            )
            runner.start(db_path, run_id=run_id, ticker=ticker,
                         trade_date=trade_date.isoformat())
            st.session_state["active_run_id"] = run_id
            st.session_state["selected_run_id"] = run_id
            st.rerun()

    # 활성 run 진행 표시
    if active_id:
        run = db.get_run(db_path, active_id)
        if run:
            st.caption(f"실행 중: `{active_id}` ({run['ticker']} · {run['trade_date']})")
            _render_checklist(db_path, active_id)
            if st.button("⏹ 취소"):
                runner.cancel(db_path, active_id)
                st.session_state.pop("active_run_id", None)
                st.rerun()
            if run["status"] in ("completed", "failed", "cancelled"):
                st.session_state.pop("active_run_id", None)
```

- [ ] **Step 2: import smoke**

```bash
uv run python -c "from webui.views import run_panel; print(run_panel._STATUS_ICON)"
```
Expected: `{'pending': '⬜', 'running': '🔄', 'done': '✅'}`

- [ ] **Step 3: Commit**

```bash
git add webui/views/run_panel.py
git commit -m "feat(webui): run panel — execution form + analyst progress checklist"
```

---

## Task 8: `views/results.py` — 결과 탭

**Files:**
- Create: `webui/views/results.py`

- [ ] **Step 1: 구현**

`webui/views/results.py`:
```python
"""결과 탭: 최종 결정 + 분석가별 보고서."""
from __future__ import annotations

import streamlit as st

from webui import db
from webui.ANALYSTS import STAGES


def render(db_path: str, run_id: str | None) -> None:
    if not run_id:
        st.info("실행된 분석이 없습니다.")
        return

    run = db.get_run(db_path, run_id)
    if not run:
        st.warning("선택된 run이 없습니다.")
        return

    if run["status"] == "failed":
        st.error(f"분석 실패: {run.get('error_message') or '알 수 없음'}")
        return
    if run["status"] == "cancelled":
        st.warning("취소된 분석입니다.")
        return

    progress = db.get_analysts(db_path, run_id)

    # 탭 라벨: 최종 결정 + STAGES (보고서가 있는 단계만)
    tab_labels = ["🎯 최종결정"]
    available_keys = []
    for s in STAGES:
        p = progress.get(s["key"])
        if p and p.get("report"):
            tab_labels.append(s["label"])
            available_keys.append(s["key"])

    tabs = st.tabs(tab_labels)

    with tabs[0]:
        if run["status"] != "completed":
            st.info("아직 완료되지 않았습니다.")
        else:
            action = run.get("final_action") or "—"
            color = {"BUY": "🟢", "HOLD": "🟡", "SELL": "🔴"}.get(action, "⚪")
            st.markdown(f"## {color} {action}")
            if run.get("stop_loss"):
                st.metric("Stop Loss", f"{run['stop_loss']:,.0f}")
            if run.get("position_sizing"):
                st.write(f"**Position Sizing:** {run['position_sizing']}")
            if run.get("final_reasoning"):
                with st.expander("전체 reasoning"):
                    st.markdown(run["final_reasoning"])

    for i, key in enumerate(available_keys, start=1):
        with tabs[i]:
            st.markdown(progress[key].get("report") or "_no content_")
```

- [ ] **Step 2: import smoke**

```bash
uv run python -c "from webui.views import results; print(results.render)"
```
Expected: 함수 객체 출력.

- [ ] **Step 3: Commit**

```bash
git add webui/views/results.py
git commit -m "feat(webui): results view — final decision + per-analyst tabs"
```

---

## Task 9: `app.py` — Streamlit 엔트리 + polling

**Files:**
- Create: `webui/app.py`

`app.py`는 라우팅 + DB 경로 결정 + 1초 polling 루프.

- [ ] **Step 1: 구현**

`webui/app.py`:
```python
"""Streamlit 엔트리.

실행: streamlit run webui/app.py
"""
from __future__ import annotations

import os
import time

import streamlit as st

from tradingagents.default_config import DEFAULT_CONFIG
from webui import db
from webui.views import sidebar, search, run_panel, results


def _db_path() -> str:
    cache_dir = DEFAULT_CONFIG.get("data_cache_dir") or os.path.expanduser(
        "~/.tradingagents_cache"
    )
    os.makedirs(cache_dir, exist_ok=True)
    return os.path.join(cache_dir, "webui.sqlite3")


def main() -> None:
    st.set_page_config(
        page_title="TradingAgents · Korea",
        page_icon="📈",
        layout="wide",
    )
    db_path = _db_path()
    db.init_db(db_path)

    model_cfg = sidebar.render(db_path)

    st.title("TradingAgents · Korea")

    # 1. 종목 검색
    sym = st.text_input("🔍 종목 검색 (코드 또는 종목명)", value=st.session_state.get("symbol", ""))
    if sym:
        st.session_state["symbol"] = sym
        info = search.render(sym)
        ticker = info["code"] if info else None
    else:
        ticker = None

    st.divider()

    # 2. 실행 폼 + 진행
    run_panel.render(db_path, ticker=ticker, model_cfg=model_cfg)

    st.divider()

    # 3. 결과
    selected = st.session_state.get("selected_run_id")
    st.subheader("📊 결과")
    results.render(db_path, selected)

    # 4. polling — active run이 있으면 1초 뒤 rerun
    active = st.session_state.get("active_run_id")
    if active:
        run = db.get_run(db_path, active)
        if run and run["status"] == "running":
            time.sleep(1.0)
            st.rerun()


if __name__ == "__main__":
    main()
```

- [ ] **Step 2: 임포트 체크**

```bash
uv run python -c "from webui import app; print(app._db_path())"
```
Expected: `webui.sqlite3` 절대 경로 출력 (예: `C:\Users\arina\.tradingagents_cache\webui.sqlite3` 또는 `data_cache_dir`).

- [ ] **Step 3: Streamlit 기동 smoke (manual)**

```bash
uv run --env-file .env streamlit run webui/app.py --server.address 127.0.0.1
```
- 브라우저 `http://127.0.0.1:8501` 접속
- 사이드바: Anthropic, Sonnet 4.6, Haiku 4.5 보이는지
- 종목 입력 `005930` → 차트 + DART 정보 표시
- 분석 시작 클릭 (옵션) → 체크리스트 진행

`Ctrl+C` 로 종료.

- [ ] **Step 4: Commit**

```bash
git add webui/app.py
git commit -m "feat(webui): streamlit entry — routing + polling loop"
```

---

## Task 10: README + smoke 절차

**Files:**
- Modify: `README.md`

- [ ] **Step 1: README 끝에 섹션 추가**

기존 README 끝에 다음 블록 추가:

```markdown
## 웹 UI (Streamlit)

CLI 대신 브라우저에서 사용하려면:

```bash
uv sync
uv run --env-file .env streamlit run webui/app.py --server.address 127.0.0.1
```

기본 주소: `http://127.0.0.1:8501`.

요구사항:
- `.env`에 `ANTHROPIC_API_KEY` (필수), `DART_API_KEY` (선택, 한국 재무 데이터).
- 인증·HTTPS·외부 노출은 적용되지 않았습니다 — **로컬 전용**.

지원 종목: 6자리 KRX 코드(예: `005930`) 또는 한국어 종목명(`삼성전자`).
SQLite 캐시: `<data_cache_dir>/webui.sqlite3`.
```

- [ ] **Step 2: Commit**

```bash
git add README.md
git commit -m "docs(webui): README — streamlit 실행 절차"
```

---

## Task 11: 회귀 테스트 + 풀 smoke 한 사이클

- [ ] **Step 1: 전체 pytest 회귀**

```bash
uv run pytest tests/ -v
```
Expected: 기존 116 + 신규 webui 테스트 (대략 30+) 전부 PASS.

- [ ] **Step 2: 풀 smoke — 실제 종목 분석 한 번**

```bash
uv run --env-file .env streamlit run webui/app.py --server.address 127.0.0.1
```

브라우저에서:
1. 종목 `178320` 입력 → 차트·DART 정보 표시 확인
2. 기준일 `2026-05-21` 선택 → ▶ 분석 시작
3. 체크리스트가 단계별로 진행되는지 시각 확인 (Market → Sentiment → ... → Manager)
4. 완료 후 🎯 최종결정 탭에 SELL/HOLD/BUY 표시
5. 사이드바 히스토리에 새 항목 추가, 클릭 시 다시 로드되는지

문제 발견 시 해당 Task로 돌아가 수정 + 회귀 재실행.

- [ ] **Step 3: 최종 commit (회귀 결과)**

회귀 통과만 확인되면 별도 commit 불필요. 만약 fix가 필요했다면:

```bash
git add <fixed-files>
git commit -m "fix(webui): <issue summary>"
```

---

## 미해결·후속 (spec §9에서 인용)

- StockTwits / Reddit sentiment → 별도 후속에서 네이버 뉴스로 fold-in
- 차트 지표 오버레이 (이동평균·RSI)
- 외부 배포 (Streamlit Cloud / VPS)
- DART `fetch_insider` elestock/majorstock 매핑

이 plan에서는 **범위 외**.
