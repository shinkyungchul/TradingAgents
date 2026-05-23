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
