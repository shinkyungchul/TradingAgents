"""Streamlit 엔트리.

실행: streamlit run webui/app.py

배포 환경 (Streamlit Community Cloud) 지원:
- st.secrets["APP_PASSWORD"] — 비밀번호 게이트 (값이 있으면 활성, 없으면 통과)
- st.secrets["ANTHROPIC_API_KEY"] / DART_API_KEY / OPENAI_API_KEY / GOOGLE_API_KEY
  → os.environ 으로 주입되어 subprocess가 상속
- 일일 분석 횟수 한도 (WEBUI_DAILY_RUN_LIMIT, 기본 20) — 비번 유출 대비 안전망
"""
from __future__ import annotations

import os
import time

import streamlit as st


# ── 0. Env 주입 (tradingagents import 보다 먼저) ─────────────────────────
# 로컬 dev: .env 파일 → python-dotenv
# Streamlit Cloud: st.secrets → os.environ
def _load_dotenv_if_present() -> None:
    try:
        from dotenv import load_dotenv
    except ImportError:
        return
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    env_path = os.path.join(root, ".env")
    if os.path.exists(env_path):
        load_dotenv(env_path, override=False)


def _inject_secrets_to_env() -> None:
    """Streamlit Cloud st.secrets → os.environ. subprocess가 자동 상속.

    .streamlit/secrets.toml 이 없으면 st.secrets 접근이 FileNotFoundError —
    그 경우 (= 로컬 dev) skip.
    """
    try:
        for key in (
            "ANTHROPIC_API_KEY", "OPENAI_API_KEY",
            "GOOGLE_API_KEY", "DART_API_KEY",
        ):
            if key in st.secrets and not os.environ.get(key):
                os.environ[key] = str(st.secrets[key])
    except (FileNotFoundError, st.errors.StreamlitSecretNotFoundError):
        pass


_load_dotenv_if_present()
_inject_secrets_to_env()


# ── 1. 이제 tradingagents import 안전 (DEFAULT_CONFIG가 env 읽음) ────────
from tradingagents.default_config import DEFAULT_CONFIG  # noqa: E402
from webui import db  # noqa: E402
from webui.views import sidebar, search, run_panel, results  # noqa: E402


DAILY_RUN_LIMIT = int(os.environ.get("WEBUI_DAILY_RUN_LIMIT", "20"))


def _db_path() -> str:
    cache_dir = DEFAULT_CONFIG.get("data_cache_dir") or os.path.expanduser(
        "~/.tradingagents_cache"
    )
    os.makedirs(cache_dir, exist_ok=True)
    return os.path.join(cache_dir, "webui.sqlite3")


def _get_secret(key: str) -> str | None:
    try:
        return st.secrets.get(key)
    except (FileNotFoundError, st.errors.StreamlitSecretNotFoundError):
        return None


def check_password() -> bool:
    """비번 게이트. APP_PASSWORD secret 미설정 시 (로컬 dev) 통과."""
    expected = _get_secret("APP_PASSWORD")
    if not expected:
        return True
    if st.session_state.get("auth_ok"):
        return True

    st.title("🔒 TradingAgents · Korea")
    st.caption("접근 비밀번호가 필요합니다.")
    pwd = st.text_input("비밀번호", type="password", key="_pwd_input")
    if pwd:
        if pwd == expected:
            st.session_state["auth_ok"] = True
            st.rerun()
        else:
            st.error("비밀번호가 올바르지 않습니다.")
    return False


def main() -> None:
    st.set_page_config(
        page_title="TradingAgents · Korea",
        page_icon="📈",
        layout="wide",
    )
    if not check_password():
        return

    db_path = _db_path()
    db.init_db(db_path)

    model_cfg = sidebar.render(db_path)

    st.title("TradingAgents · Korea")

    # 일일 한도 표시
    today_count = db.count_runs_today(db_path)
    remaining = max(0, DAILY_RUN_LIMIT - today_count)
    st.caption(f"📊 오늘 분석 사용량: {today_count}/{DAILY_RUN_LIMIT} (잔여 {remaining})")

    # 1. 종목 검색
    sym = st.text_input(
        "🔍 종목 검색 (코드 또는 종목명)",
        value=st.session_state.get("symbol", ""),
    )
    if sym:
        st.session_state["symbol"] = sym
        info = search.render(sym)
        ticker = info["code"] if info else None
    else:
        ticker = None

    st.divider()

    # 2. 실행 폼 + 진행 (한도 초과 시 차단)
    if remaining > 0:
        run_panel.render(db_path, ticker=ticker, model_cfg=model_cfg)
    else:
        st.error(
            f"⛔ 오늘 일일 분석 한도({DAILY_RUN_LIMIT}회)를 모두 소진했습니다. "
            "자정(UTC) 이후 초기화됩니다."
        )

    st.divider()

    # 3. 결과
    selected = st.session_state.get("selected_run_id")
    st.subheader("📊 결과")
    results.render(db_path, selected)

    # 4. polling
    active = st.session_state.get("active_run_id")
    if active:
        run = db.get_run(db_path, active)
        if run and run["status"] == "running":
            time.sleep(1.0)
            st.rerun()


if __name__ == "__main__":
    main()
