from datetime import date

import streamlit as st

from diamond_rep import repository as repo
from diamond_rep import theme as t
from diamond_rep.constants import ACTIVITY_TYPES
from diamond_rep.ui import empty_notice, flash, form_error, required_hint, show_flash, player_select


def render() -> None:
    t.section_title("활동 타임라인")
    show_flash()

    tab_timeline, tab_new = st.tabs(["타임라인", "활동 기록"])

    with tab_timeline:
        pid = player_select("선수", key="tl_player", include_all=True)
        df = repo.list_activities(player_id=pid, limit=100)
        t.note(f"최근 활동 {len(df)}건 표시")
        if df.empty:
            if pid:
                empty_notice("선택한 선수의 활동 기록이 없습니다. '활동 기록' 탭에서 첫 기록을 남기세요.")
            else:
                empty_notice("기록된 활동이 없습니다. '활동 기록' 탭에서 첫 기록을 남기세요.")
        for r in t.records(df):
            body, action = st.columns([14, 1], vertical_alignment="center")
            with body:
                agent = f" · {t.esc(r['assigned_agent'])}" if r["assigned_agent"] else ""
                nxt = ""
                if r["next_action"]:
                    when = t.fmt_date(r["next_action_date"]) if r["next_action_date"] else "일정 미정"
                    nxt = f'<div class="dr-tl-next"><b>다음 업무</b> · {t.esc(r["next_action"])} ({when})</div>'
                t.render(
                    f'<div class="dr-tl"><span class="dr-tl-dot"></span><div class="dr-card">'
                    f'<div class="dr-tl-head"><span class="dr-strong dr-num">{t.fmt_date(r["activity_date"])}</span>'
                    f'<span class="dr-strong">{t.esc(r["player_name"])}</span>{t.badge(r["activity_type"], "info")}'
                    f'<span class="dr-sub" style="display:inline">{agent[3:]}</span></div>'
                    f'<p class="dr-tl-body">{t.esc(r["description"])}</p>{nxt}</div></div>')
            if action.button("", icon=":material/delete:", key=f"del_act_{r['activity_id']}", help="활동 기록 삭제"):
                repo.delete_activity(r["activity_id"])
                flash("활동 기록을 삭제했습니다.", "warning")
                st.rerun()

    with tab_new:
        pid = player_select("관련 선수", key="new_act_player")
        with st.form("new_activity", clear_on_submit=True):
            required_hint()
            c1, c2 = st.columns(2)
            with c1:
                atype = st.selectbox("활동 유형", ACTIVITY_TYPES)
                agent = st.text_input("담당자")
            with c2:
                adate = st.date_input("활동 날짜", date.today(), format="YYYY-MM-DD")
                next_action = st.text_input("다음 업무")
                next_date = st.date_input("후속 업무 예정일", value=None, format="YYYY-MM-DD")
            description = st.text_area("활동 내용 *", height=110)
            t.note("다음 업무를 입력하면 '일정 및 업무'에도 자동 등록됩니다.")
            if st.form_submit_button("활동 기록", type="primary"):
                try:
                    repo.add_activity(dict(player_id=pid, activity_type=atype, activity_date=adate,
                                           description=description, assigned_agent=agent,
                                           next_action=next_action, next_action_date=next_date))
                except ValueError as e:
                    form_error(e)
                else:
                    flash("활동을 기록했습니다.")
                    st.rerun()


if __name__ == "__main__":
    render()
