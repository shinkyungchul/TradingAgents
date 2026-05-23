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
    """예: '🟢 SELL · 178320 · 2026-05-21'"""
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
