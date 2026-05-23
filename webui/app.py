"""Streamlit 엔트리.

실행: streamlit run webui/app.py
"""
from __future__ import annotations

import os
import time

import streamlit as st

from tradingagents.default_config import DEFAULT_CONFIG
from webui import db
from webui.views import sidebar, search, run_panel, results


def _db_path() -> str:
    cache_dir = DEFAULT_CONFIG.get("data_cache_dir") or os.path.expanduser(
        "~/.tradingagents_cache"
    )
    os.makedirs(cache_dir, exist_ok=True)
    return os.path.join(cache_dir, "webui.sqlite3")


def main() -> None:
    st.set_page_config(
        page_title="TradingAgents · Korea",
        page_icon="📈",
        layout="wide",
    )
    db_path = _db_path()
    db.init_db(db_path)

    model_cfg = sidebar.render(db_path)

    st.title("TradingAgents · Korea")

    # 1. 종목 검색
    sym = st.text_input("🔍 종목 검색 (코드 또는 종목명)", value=st.session_state.get("symbol", ""))
    if sym:
        st.session_state["symbol"] = sym
        info = search.render(sym)
        ticker = info["code"] if info else None
    else:
        ticker = None

    st.divider()

    # 2. 실행 폼 + 진행
    run_panel.render(db_path, ticker=ticker, model_cfg=model_cfg)

    st.divider()

    # 3. 결과
    selected = st.session_state.get("selected_run_id")
    st.subheader("📊 결과")
    results.render(db_path, selected)

    # 4. polling — active run이 있으면 1초 뒤 rerun
    active = st.session_state.get("active_run_id")
    if active:
        run = db.get_run(db_path, active)
        if run and run["status"] == "running":
            time.sleep(1.0)
            st.rerun()


if __name__ == "__main__":
    main()
