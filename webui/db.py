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
            "SELECT * FROM runs ORDER BY started_at DESC, run_id DESC LIMIT ?", (limit,)
        ).fetchall()
    return [dict(r) for r in rows]


def count_runs_today(db_path: str) -> int:
    """오늘(UTC) 시작된 run 개수. 일일 한도 계산용."""
    today = datetime.utcnow().strftime("%Y-%m-%d")
    with _conn(db_path) as c:
        row = c.execute(
            "SELECT COUNT(*) AS cnt FROM runs WHERE started_at LIKE ?",
            (f"{today}%",),
        ).fetchone()
    return int(row["cnt"]) if row else 0
