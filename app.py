"""BATTERY 시연 배포 버전 - 시연 데이터가 자동 준비되는 야구 에이전시 CRM.

기본값은 시연 모드(BATTERY_DEMO=1)다. 시연 DB가 없으면 한도윤 포함
가상 데이터를 실행일 기준으로 자동 생성하고, 외부 AI 호출은 하지 않는다.
일반 모드로 실행하려면 BATTERY_DEMO=0 을 설정한다.
"""
import os

os.environ.setdefault("BATTERY_DEMO", "1")

import streamlit as st

from diamond_rep import __version__
from diamond_rep.demo_mode import (
    DEMO_BANNER,
    ensure_demo_database,
    initialize_for_deploy,
    is_demo_mode,
)
from diamond_rep.theme import apply_theme

st.set_page_config(
    page_title="BATTERY | Agency Workspace",
    page_icon="⚾",
    layout="wide",
    initial_sidebar_state="expanded",
)


@st.cache_resource(show_spinner=False)
def _initialize_application() -> dict:
    """DB 및 시연 데이터를 앱 프로세스에서 최초 한 번만 준비한다."""
    return initialize_for_deploy()


_initialize_application()
apply_theme()

pages = [
    st.Page("views/home.py", title="대시보드", icon=":material/dashboard:", default=True),
    st.Page("views/agency_management.py", title="에이전시 관리", icon=":material/groups:"),
    st.Page("views/business_management.py", title="계약 및 사업 관리", icon=":material/handshake:"),
    st.Page("views/work_management.py", title="업무 관리", icon=":material/calendar_month:"),
    st.Page("views/player_analysis.py", title="선수 분석", icon=":material/monitoring:"),
]
navigation = st.navigation(pages)

with st.sidebar:
    st.html(
        '<div class="dr-brand"><div class="dr-brand-mark"></div>'
        '<div><div class="dr-brand-name">BATTERY</div>'
        '<div class="dr-brand-sub">BASEBALL AGENCY CRM</div>'
        '<div class="dr-brand-sub2">PLAYER INTELLIGENCE</div></div></div>'
    )
    if is_demo_mode():
        st.html(
            '<div style="background:#FFF3C4;color:#4A3F00;border-left:5px solid #C0392B;'
            'border-radius:12px;padding:14px 16px;font-size:15px;line-height:1.6;'
            f'margin-bottom:10px;">⚾ {DEMO_BANNER}</div>'
        )
        if st.button("시연 데이터 초기화", use_container_width=True):
            ensure_demo_database(force=True)
            st.rerun()
    st.html('<div class="dr-side-section">MAIN WORKSPACE</div>')
    st.html(
        f'<div class="dr-side-foot">Managing Players. Building Careers.'
        f'<b>v{__version__}</b></div>'
    )

navigation.run()
