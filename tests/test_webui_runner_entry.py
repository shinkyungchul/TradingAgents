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
