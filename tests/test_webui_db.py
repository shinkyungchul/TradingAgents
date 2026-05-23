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


if __name__ == "__main__":
    unittest.main()
