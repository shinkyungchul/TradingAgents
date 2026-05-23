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
