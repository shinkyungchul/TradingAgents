"""subprocess 진입점.

사용: python -m webui._runner_entry <ticker> <date>
stdout 으로 ::WEBUI:: 이벤트만 emit, 그 외 로그는 stderr.
"""
from __future__ import annotations

import re
import sys
import traceback
from typing import TYPE_CHECKING, Any

from webui import parser
from webui.ANALYSTS import STAGES, STAGE_KEYS, REPORT_SECTION_TO_STAGE

if TYPE_CHECKING:
    from tradingagents.graph.trading_graph import TradingAgentsGraph


def _build_graph() -> "TradingAgentsGraph":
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
        # 주의: graph 빌드 실패 시 이 시작 이벤트는 done 없이 남음 (reader가 처리).
        for stage in STAGE_KEYS[:4]:  # 4 selectable analysts (rest are fixed teams)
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
        emitted_done = {stage for section, stage in REPORT_SECTION_TO_STAGE.items()
                        if isinstance(state, dict) and state.get(section)}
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


def main() -> int:
    if len(sys.argv) < 3:
        _emit(parser.emit_error("usage: _runner_entry.py <ticker> <trade_date>"))
        return 2
    return run(ticker=sys.argv[1], trade_date=sys.argv[2])


if __name__ == "__main__":
    sys.exit(main())
