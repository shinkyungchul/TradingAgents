"""웹 UI 진행 체크리스트 단계 정의.

CLI의 MessageBuffer.ANALYST_MAPPING / FIXED_AGENTS 와 일관되도록 매핑.
spec §3 의 8단계 체크리스트를 표현한다.
"""
from __future__ import annotations
from typing import TypedDict


class Stage(TypedDict):
    key: str            # 내부 식별자 (DB analyst 컬럼에 저장)
    label: str          # UI 표시 라벨 (한국어 가능)
    agent: str          # CLI MessageBuffer agent 이름 (완료 판정 기준)


# spec §3 체크리스트 8단계. 순서가 UI 표시 순서.
STAGES: list[Stage] = [
    {"key": "market",        "label": "Market",          "agent": "Market Analyst"},
    {"key": "social",        "label": "Sentiment",       "agent": "Sentiment Analyst"},
    {"key": "news",          "label": "News",            "agent": "News Analyst"},
    {"key": "fundamentals",  "label": "Fundamentals",    "agent": "Fundamentals Analyst"},
    {"key": "research",      "label": "Bull/Bear Debate","agent": "Research Manager"},
    {"key": "trader",        "label": "Trader",          "agent": "Trader"},
    {"key": "risk",          "label": "Risk Team",       "agent": "Conservative Analyst"},
    {"key": "manager",       "label": "Portfolio Manager","agent": "Portfolio Manager"},
]

STAGE_KEYS: list[str] = [s["key"] for s in STAGES]
STAGE_BY_KEY: dict[str, Stage] = {s["key"]: s for s in STAGES}
STAGE_BY_AGENT: dict[str, Stage] = {s["agent"]: s for s in STAGES}

# CLI report_sections → STAGE key 매핑 (report_chunk emit 시 사용).
# 주의: "risk" stage는 의도적으로 누락 — CLI MessageBuffer.REPORT_SECTIONS 에
# risk 보고서가 없고, 위험 토론 결과는 final_trade_decision 안에 흡수됨.
# Task 3 (_runner_entry.py)는 risk stage 완료를 agent-status로 emit해야 한다.
REPORT_SECTION_TO_STAGE: dict[str, str] = {
    "market_report":          "market",
    "sentiment_report":       "social",
    "news_report":            "news",
    "fundamentals_report":    "fundamentals",
    "investment_plan":        "research",
    "trader_investment_plan": "trader",
    "final_trade_decision":   "manager",
}
