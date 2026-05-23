"""runner: Popen wrapper + DB 통합 테스트.

실제 Popen 대신 io.StringIO 기반 fake process 주입.
"""
import os
import tempfile
import unittest
from io import StringIO
from unittest.mock import patch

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
            self.assertFalse(handle.is_alive(), "drain thread did not finish in time")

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
            self.assertFalse(handle.is_alive(), "drain thread did not finish in time")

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
            self.assertFalse(h.is_alive(), "drain thread did not finish in time")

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
