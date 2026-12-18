"""선수 분석: 경기력 분석, 예상 계약 가치, AI 설명 보고서를 통합한다."""
import streamlit as st

from diamond_rep import theme as t
from views.performance_hub import render as render_performance
from views.player_valuation import render as render_valuation
from views.ai_negotiation_reports import render as render_ai_report


def run() -> None:
    t.page_header(
        "선수 분석",
        "선수의 현재 성적과 시즌 변화를 살펴보고, 예상 가치와 AI 분석 의견을 확인합니다.",
    )
    performance_tab, valuation_tab, ai_tab = st.tabs(
        ["경기력 분석", "예상 계약 가치", "AI 분석 보고서"]
    )
    with performance_tab:
        render_performance()
    with valuation_tab:
        render_valuation()
    with ai_tab:
        render_ai_report()


run()
