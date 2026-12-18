import streamlit as st

from diamond_rep import repository as repo
from diamond_rep import theme as t
from diamond_rep.constants import CONTRACT_STATUSES, CONTRACT_TYPES, EXPIRING_DAYS
from diamond_rep.tables import contracts_table
from diamond_rep.ui import (
    contract_fields, empty_notice, filter_reset_button, flash, form_error,
    no_result_notice, player_select, show_flash,
)


def render() -> None:
    t.section_title("계약 관리")
    show_flash()

    tab_list, tab_new, tab_edit = st.tabs(["계약 목록", "계약 등록", "수정 / 삭제"])

    with tab_list:
        deadlines = repo.contract_deadlines()
        if not deadlines.empty:
            overdue_count = int((deadlines["days_left"] < 0).sum())
            due_count = len(deadlines) - overdue_count
            names = ", ".join(f"{r.player_name}({t.fmt_date(r.end_date)[5:]})" for r in deadlines.head(3).itertuples())
            message = f"기간 경과 {overdue_count}건 · 만료 임박 {due_count}건"
            t.render(f'<div class="dr-callout">{t.icon("warning")}<span><b>계약 상태 확인 필요 ({len(deadlines)}건)</b> · '
                     f'{t.esc(message)}. {t.esc(names)} 등 대상 계약의 갱신 또는 종료 상태를 확인하세요.</span></div>')

        f1, f2, f3, f4 = st.columns([1, 1, 1, 0.6])
        pid = f1.selectbox("선수", [None] + [int(i) for i in repo.list_players()["player_id"]],
                           format_func=lambda i: "전체" if i is None else repo.get_player(i)["name"],
                           key="ct_player")
        status = f2.selectbox("계약 상태", CONTRACT_STATUSES, index=None, placeholder="전체", key="ct_status")
        ctype = f3.selectbox("계약 유형", CONTRACT_TYPES, index=None, placeholder="전체", key="ct_type")
        with f4:
            st.write("")
            filter_reset_button({"ct_player": None, "ct_status": None, "ct_type": None}, key="ct_reset")
        df = repo.list_contracts(pid, status, ctype)
        t.section_title("계약 목록", f"{len(df)}건 표시")
        if df.empty and (pid or status or ctype):
            no_result_notice("계약이")
        elif df.empty:
            empty_notice("등록된 계약이 없습니다. '계약 등록' 탭에서 계약을 추가하세요.")
        else:
            contracts_table(df)

    with tab_new:
        pid = player_select("계약 대상 선수", key="new_contract_pid")
        with st.form("new_contract", clear_on_submit=True):
            data = contract_fields("new_contract")
            if st.form_submit_button("계약 등록", type="primary"):
                try:
                    repo.add_contract({**data, "player_id": pid})
                except ValueError as e:
                    form_error(e)
                else:
                    flash("계약을 등록했습니다.")
                    st.rerun()

    with tab_edit:
        df = repo.list_contracts()
        if df.empty:
            empty_notice("등록된 계약이 없습니다. '계약 등록' 탭에서 계약을 먼저 추가하세요.")
        else:
            labels = {int(r.contract_id): f"#{r.contract_id} {r.player_name} · {r.contract_type} · {r.contract_status}"
                      for r in df.itertuples()}
            cid = st.selectbox("수정할 계약", list(labels), format_func=labels.get, key="edit_cid")
            contract = repo.get_contract(cid)
            with st.form(f"edit_contract_{cid}"):
                data = contract_fields(f"edit_contract_{cid}", contract)
                if st.form_submit_button("변경 사항 저장", type="primary"):
                    try:
                        repo.update_contract(cid, data)
                    except ValueError as e:
                        form_error(e)
                    else:
                        flash("계약 정보를 수정했습니다.")
                        st.rerun()
            with st.expander("계약 삭제"):
                confirm = st.checkbox("삭제에 동의합니다.", key=f"confirm_del_ct_{cid}")
                if st.button("계약 삭제", disabled=not confirm, key=f"del_ct_{cid}"):
                    repo.delete_contract(cid)
                    flash("계약을 삭제했습니다.", "warning")
                    st.rerun()


if __name__ == "__main__":
    render()
