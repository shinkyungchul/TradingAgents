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
                         trade_date=trade_date.isoformat(),
                         model_cfg=model_cfg)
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
        else:
            # run row가 사라진 경우 — stale session 키 제거하여 submit 버튼 복구
            st.session_state.pop("active_run_id", None)
