"""subprocess wrapper.

start(): Popen 으로 _runner_entry.py 실행. 백그라운드 스레드가 stdout 파싱
       → db 업데이트. 메인 스레드는 즉시 반환 (Streamlit polling).
cancel(): PID 종료 시도 + DB status=cancelled.
"""
from __future__ import annotations

import os
import signal
import subprocess
import sys
import threading
from webui import db, parser


def _spawn(
    ticker: str,
    trade_date: str,
    model_cfg: dict | None = None,
) -> subprocess.Popen:
    """별도 함수 — 테스트에서 patch.

    model_cfg: {"provider": ..., "deep_llm": ..., "quick_llm": ...} → subprocess env에
    TRADINGAGENTS_* override로 주입. DEFAULT_CONFIG 가 import 시점에 이 env vars를 읽음.
    """
    project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    env_file = os.path.join(project_root, ".env")
    cmd = ["uv", "run"]
    if os.path.exists(env_file):
        # uv가 Windows 절대경로 backslash를 잘못 처리해서 ".env" relative로 전달.
        # cwd=project_root 이라 안전.
        cmd += ["--env-file", ".env"]
    cmd += ["python", "-X", "utf8", "-m", "webui._runner_entry", ticker, trade_date]

    env = os.environ.copy()
    if model_cfg:
        if model_cfg.get("provider"):
            env["TRADINGAGENTS_LLM_PROVIDER"] = model_cfg["provider"]
        if model_cfg.get("deep_llm"):
            env["TRADINGAGENTS_DEEP_THINK_LLM"] = model_cfg["deep_llm"]
        if model_cfg.get("quick_llm"):
            env["TRADINGAGENTS_QUICK_THINK_LLM"] = model_cfg["quick_llm"]

    return subprocess.Popen(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        bufsize=1,
        cwd=project_root,
        env=env,
    )


def _is_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    try:
        if sys.platform == "win32":
            import ctypes
            PROCESS_QUERY = 0x0400
            h = ctypes.windll.kernel32.OpenProcess(PROCESS_QUERY, False, pid)
            if not h:
                return False
            exit_code = ctypes.c_ulong()
            ctypes.windll.kernel32.GetExitCodeProcess(h, ctypes.byref(exit_code))
            ctypes.windll.kernel32.CloseHandle(h)
            return exit_code.value == 259  # STILL_ACTIVE
        os.kill(pid, 0)
        return True
    except (OSError, ProcessLookupError, PermissionError):
        return False


def _kill_pid(pid: int) -> None:
    try:
        if sys.platform == "win32":
            subprocess.run(["taskkill", "/PID", str(pid), "/F", "/T"],
                           capture_output=True, timeout=5)
        else:
            os.kill(pid, signal.SIGTERM)
    except Exception:
        pass


def _drain(db_path: str, run_id: str, proc: subprocess.Popen) -> None:
    """stdout을 끝까지 읽으며 parser → db 업데이트."""
    error_text: str | None = None
    final_emitted = False
    try:
        for raw in proc.stdout:
            line = raw.rstrip("\n")
            ev = parser.parse_line(line)
            if ev is None:
                continue
            if ev["event"] == "analyst_start":
                db.upsert_analyst(db_path, run_id, ev["stage"], "running")
            elif ev["event"] == "analyst_done":
                db.upsert_analyst(db_path, run_id, ev["stage"], "done")
            elif ev["event"] == "report_chunk":
                db.upsert_analyst(
                    db_path, run_id, ev["stage"], "running", report=ev["text"]
                )
            elif ev["event"] == "final":
                db.finish_run(
                    db_path, run_id,
                    status="completed",
                    final_action=ev["action"],
                    final_reasoning=ev["reasoning"],
                    stop_loss=ev["stop_loss"],
                    position_sizing=ev["position_sizing"],
                )
                final_emitted = True
            elif ev["event"] == "error":
                error_text = ev["message"]
        try:
            proc.wait(timeout=30)
        except subprocess.TimeoutExpired:
            # 자식 프로세스가 stdout EOF 이후에도 30초간 종료 안 됨 → 강제 kill
            _kill_pid(proc.pid)
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                pass
    finally:
        # 종료 처리
        if not final_emitted:
            stderr_tail = ""
            try:
                stderr_tail = (proc.stderr.read() if proc.stderr else "") or ""
            except Exception:
                pass
            db.finish_run(
                db_path, run_id,
                status="failed",
                error_message=(error_text or stderr_tail[-500:] or "abnormal exit"),
            )


def start(
    db_path: str,
    *,
    run_id: str,
    ticker: str,
    trade_date: str,
    model_cfg: dict | None = None,
) -> threading.Thread | None:
    """Popen 시작 + drain thread 시작. 메인 스레드 즉시 반환.

    model_cfg: sidebar에서 선택한 {"provider", "deep_llm", "quick_llm"} 전달 시
    subprocess의 TRADINGAGENTS_* env로 주입됨.
    """
    existing = db.get_run(db_path, run_id)
    if existing and existing.get("status") == "running" and existing.get("pid"):
        if _is_alive(existing["pid"]):
            # 이미 실행 중 — 새 process 생성 금지
            return None
    if not existing:
        db.create_run(db_path, run_id=run_id, ticker=ticker, trade_date=trade_date)
    proc = _spawn(ticker, trade_date, model_cfg=model_cfg)
    db.set_pid(db_path, run_id, proc.pid)
    t = threading.Thread(target=_drain, args=(db_path, run_id, proc), daemon=True)
    t.start()
    return t


def cancel(db_path: str, run_id: str) -> None:
    row = db.get_run(db_path, run_id)
    if not row:
        return
    if row.get("status") != "running":
        return  # 이미 종료된 run — 덮어쓰지 않음
    pid = row.get("pid") or 0
    if pid and _is_alive(pid):
        _kill_pid(pid)
    db.finish_run(db_path, run_id, status="cancelled",
                  error_message="cancelled by user")


def is_alive(db_path: str, run_id: str) -> bool:
    row = db.get_run(db_path, run_id)
    if not row or not row.get("pid"):
        return False
    return _is_alive(row["pid"])
