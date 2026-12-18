"""에이전시 관리: 기존 선수 CRM과 에이전트 디렉터리를 제공한다."""
import streamlit as st

from diamond_rep import theme as t
from views.players import render as render_players
from views.agents import render as render_agents


def run() -> None:
    t.page_header("에이전시 관리", "선수 프로필과 담당 에이전트 정보를 관리합니다.")
    players_tab, agents_tab = st.tabs(["선수 관리", "에이전트 관리"])
    with players_tab:
        render_players()
    with agents_tab:
        render_agents()


run()
