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
    # stage 키와 action(BUY/HOLD/SELL)은 `::`를 포함하지 않는다고 가정.
    # base64 payload는 [A-Za-z0-9+/=] 만 사용하므로 안전.
    parts = line[len(_PREFIX):].split("::")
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
    except (ValueError, UnicodeDecodeError, base64.binascii.Error):
        # base64 / utf-8 / float 변환 실패 모두 graceful 처리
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
