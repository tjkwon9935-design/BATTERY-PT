"""선수 가치와 AI 기능을 모아둔 화면."""
import importlib
import streamlit as st

from diamond_rep import theme as t


def run() -> None:
    t.page_header(
        "선수 가치 및 AI",
        "선수의 기록과 계약 자료를 바탕으로 예상 가치를 확인하고, AI가 결과를 쉽게 정리합니다.",
    )

    valuation_tab, report_tab = st.tabs(["예상 계약 가치", "AI 분석 보고서"])
    with valuation_tab:
        from views.player_valuation import render as render_valuation
        render_valuation()
    with report_tab:
        from views.ai_negotiation_reports import render as render_ai_report
        render_ai_report()

    with st.expander("추가 기능: 협상 이력 관리", expanded=False):
        st.caption("협상 기록은 분석 결과를 보완하는 선택 기능입니다. 기본 분석 흐름에는 필요하지 않습니다.")
        if st.button("협상 기록 열기", key="v080_open_negotiations"):
            st.session_state["v080_show_negotiations"] = True
        if st.session_state.get("v080_show_negotiations"):
            negotiation_view = importlib.import_module("views.negotiations")
            negotiation_view.render()


run()
