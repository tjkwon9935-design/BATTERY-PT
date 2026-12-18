"""업무 관리 허브: 일정, 후속 업무, 활동 타임라인."""
import streamlit as st

from diamond_rep import theme as t
from diamond_rep.ui import show_flash
from views.schedule import render as render_schedule
from views.activities import render as render_activities
from views.crm_ai_summary import render_crm_ai_summary
from views.task_suggestions import render_suggestions


def run() -> None:
    t.page_header("업무 관리", "마감 일정과 후속 업무를 확인하고 선수 관련 활동을 기록합니다.")
    show_flash()
    schedule_tab, suggestion_tab, activity_tab = st.tabs(
        ["일정 및 업무", "후속 업무 제안", "활동 타임라인"])
    with schedule_tab:
        render_schedule()
    with suggestion_tab:
        t.section_title(
            "시스템이 제안하는 후속 업무",
            "계약 만료(90일 이내)·협상 정체(21일 이상 무소식)·면담 후 후속 기록 없음을 "
            "실제 기록에서 감지합니다. 승인해야만 업무로 등록되고, 무시한 제안은 같은 사유로 다시 나오지 않습니다.")
        render_suggestions(key_prefix="work_suggestion")
        st.divider()
        render_crm_ai_summary()
    with activity_tab:
        render_activities()


run()
