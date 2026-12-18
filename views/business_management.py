"""계약 및 사업 관리 허브: 선수 계약, 구단 협상, 스폰서십."""
import streamlit as st

from diamond_rep import theme as t
from views.contracts import render as render_contracts
from views.negotiations import render as render_negotiations
from views.sponsorships import render as render_sponsorships


def run() -> None:
    t.page_header("계약 및 사업 관리", "선수 계약부터 구단 협상과 광고·후원 계약까지 관리합니다.")
    contracts_tab, negotiations_tab, sponsorships_tab = st.tabs(
        ["선수 계약", "구단 협상", "스폰서십"]
    )
    with contracts_tab:
        render_contracts()
    with negotiations_tab:
        render_negotiations()
    with sponsorships_tab:
        render_sponsorships()


run()
