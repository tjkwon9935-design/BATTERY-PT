"""v0.2 업무 및 후속 일정 관리 화면."""
from datetime import date, timedelta

import streamlit as st

from diamond_rep import repository as repo
from diamond_rep import theme as t
from diamond_rep.constants import TASK_PRIORITIES, TASK_PRIORITY_TONES, TASK_STATUSES, TASK_STATUS_TONES
from diamond_rep.ui import (
    empty_notice, filter_reset_button, flash, form_error, no_result_notice,
    required_hint, show_flash,
)


def render() -> None:
    t.section_title("일정 및 업무 관리", "선수 관련 후속 업무와 마감일을 한 곳에서 관리합니다.")
    show_flash()

    summary = repo.task_summary()
    t.kpi_row([
        dict(label="전체 업무", value=summary["total"], icon="checklist", tone="info",
             sub=f"완료 {summary['completed']}건"),
        dict(label="진행 중", value=summary["in_progress"], icon="pending_actions", tone="info",
             sub=f"대기 {summary['pending']}건"),
        dict(label="오늘 마감", value=summary["due_today"], icon="today", tone="warning",
             sub="오늘까지 처리할 업무"),
        dict(label="기한 초과", value=summary["overdue"], icon="warning", tone="danger",
             sub="완료 처리가 필요한 업무"),
    ])

    st.write("")
    tab_list, tab_new, tab_edit = st.tabs(["업무 목록", "업무 등록", "업무 수정 · 삭제"])

    with tab_list:
        players = repo.list_players()
        player_options = [None] + [int(v) for v in players["player_id"].tolist()]
        player_names = {int(r.player_id): r.name for r in players.itertuples()}
        f1, f2, f3, f4 = st.columns([1.5, 1.2, 1.2, 1.4])
        selected_player = f1.selectbox(
            "선수", player_options, format_func=lambda v: "전체 선수" if v is None else player_names[v],
            key="task_filter_player")
        selected_status = f2.selectbox("업무 상태", ["전체"] + TASK_STATUSES, key="task_filter_status")
        selected_priority = f3.selectbox("우선순위", ["전체"] + TASK_PRIORITIES, key="task_filter_priority")
        due_bucket = f4.selectbox(
            "기한", ["전체", "기한 초과", "오늘", "7일 이내", "30일 이내", "기한 없음", "특정 날짜"],
            key="task_filter_due")
        selected_date = st.date_input("조회 기준 날짜", value=date.today(), format="YYYY-MM-DD", key="task_filter_date") \
            if due_bucket == "특정 날짜" else date.today()

        df = repo.list_tasks(
            player_id=selected_player,
            task_status=None if selected_status == "전체" else selected_status,
            priority=None if selected_priority == "전체" else selected_priority,
            due_bucket=None if due_bucket == "전체" else due_bucket,
            today=selected_date,
        )
        # 이번 주 달력 띠: 월~일, 오늘 강조, 미완료 업무 마감이 있는 날 금색 점
        today = date.today()
        monday = today - timedelta(days=today.weekday())
        due_dates = set()
        if not df.empty:
            for row in t.records(df):
                if row.get("due_date") and row.get("task_status") != "완료":
                    due_dates.add(str(row["due_date"])[:10])
        t.week_strip([
            dict(weekday="월화수목금토일"[i], day=(monday + timedelta(days=i)).day,
                 is_today=(monday + timedelta(days=i)) == today,
                 has_due=(monday + timedelta(days=i)).isoformat() in due_dates)
            for i in range(7)
        ])

        filter_reset_button(
            {"task_filter_player": None, "task_filter_status": "전체",
             "task_filter_priority": "전체", "task_filter_due": "전체"},
            key="task_reset",
        )
        t.section_title("업무 현황", f"조건에 일치하는 업무 {len(df)}건")
        if df.empty:
            if selected_player or selected_status != "전체" or selected_priority != "전체" or due_bucket != "전체":
                no_result_notice("업무가")
            else:
                empty_notice("등록된 업무가 없습니다. '업무 등록' 탭에서 새 업무를 추가하거나 활동 기록에 후속 업무를 남기세요.")
        else:
            # 분류 기준: 완료 상태는 완료 열, 미완료 중 마감일이 오늘 이전·오늘이면
            # "기한 지남 · 오늘" 열, 그 외(기한 미정 포함, 7일보다 먼 업무 포함)는
            # 누락 방지를 위해 모두 "이번 주" 열에 표시한다.
            columns: dict[str, list[dict]] = {"기한 지남 · 오늘": [], "이번 주": [], "완료": []}
            for row in t.records(df):
                due = str(row["due_date"])[:10] if row.get("due_date") else None
                if row["task_status"] == "완료":
                    columns["완료"].append(row)
                elif due and due <= today.isoformat():
                    columns["기한 지남 · 오늘"].append(row)
                else:
                    columns["이번 주"].append(row)

            agents = repo.list_agents()
            agent_portraits = (
                dict(zip(agents["name"], agents["portrait_key"])) if not agents.empty else {}
            )

            def card_for(row: dict) -> str:
                due = str(row["due_date"])[:10] if row.get("due_date") else None
                if row["task_status"] == "완료":
                    tone, badge_html = "green", t.badge("완료", "success")
                elif due:
                    days = (date.fromisoformat(due) - today).days
                    if days < 0:
                        tone, badge_html = "red", t.badge(f"D+{abs(days)} 지남", "danger")
                    elif days == 0:
                        tone, badge_html = "gold", t.badge("오늘 마감", "warning")
                    elif days <= 3:
                        tone, badge_html = "gold", t.badge(f"D-{days}", "warning")
                    else:
                        tone, badge_html = "navy", t.badge(f"D-{days}", "info")
                else:
                    tone, badge_html = "navy", t.badge("기한 미정", "neutral")
                meta_parts = [row.get("player_name")]
                if row.get("description"):
                    meta_parts.append(row["description"])
                meta_parts.append(f"우선순위 {row['priority']}")
                if due:
                    meta_parts.append(t.fmt_date(due))
                agent = row.get("assigned_agent") or "미지정"
                return t.task_card(
                    row["title"], " · ".join(str(x) for x in meta_parts if x), badge_html,
                    agent_name=agent, agent_portrait_key=agent_portraits.get(agent), tone=tone,
                )

            board_cols = st.columns(3, gap="medium")
            for col, (title, rows) in zip(board_cols, columns.items()):
                with col:
                    t.render(f'<div class="dr-board-col"><h3>{t.esc(title)} '
                             f'<span>{len(rows)}건</span></h3></div>')
                    if not rows:
                        t.render('<div class="dr-board-empty">해당 업무가 없습니다.</div>')
                    for row in rows:
                        t.render(card_for(row))
                        if row["task_status"] != "완료":
                            if st.button("완료 처리", key=f"complete_task_{row['task_id']}",
                                         type="primary", use_container_width=True):
                                repo.complete_task(int(row["task_id"]))
                                flash("업무를 완료 처리했습니다.")
                                st.rerun()
                        else:
                            if st.button("다시 열기", key=f"reopen_task_{row['task_id']}",
                                         use_container_width=True):
                                repo.reopen_task(int(row["task_id"]))
                                flash("업무를 다시 대기 상태로 변경했습니다.", "info")
                                st.rerun()

    with tab_new:
        if players.empty:
            st.info("업무를 연결할 선수가 없습니다. 먼저 선수 관리에서 선수를 등록하세요.")
        else:
            with st.form("new_task", clear_on_submit=True):
                required_hint()
                c1, c2 = st.columns(2)
                pid = c1.selectbox("관련 선수 *", [int(v) for v in players["player_id"].tolist()],
                                   format_func=lambda v: player_names[v])
                title = c2.text_input("업무 제목 *", placeholder="예: 구단 측 계약 초안 회신 확인")
                description = st.text_area("업무 설명", height=90)
                c3, c4, c5 = st.columns(3)
                due_date = c3.date_input("예정일", value=None, format="YYYY-MM-DD")
                priority = c4.selectbox("우선순위", TASK_PRIORITIES, index=1)
                status = c5.selectbox("업무 상태", TASK_STATUSES, index=0)
                agent = st.text_input("담당 에이전트")
                if st.form_submit_button("업무 등록", type="primary"):
                    try:
                        task_id = repo.add_task(dict(
                            player_id=pid, title=title, description=description, due_date=due_date,
                            priority=priority, task_status=status, assigned_agent=agent))
                    except ValueError as exc:
                        form_error(exc)
                    else:
                        flash(f"업무를 등록했습니다. (ID {task_id})")
                        st.rerun()

    with tab_edit:
        tasks = repo.list_tasks(limit=300)
        if tasks.empty:
            st.info("수정할 업무가 없습니다.")
        else:
            task_labels = {
                int(r.task_id): f"#{r.task_id} {r.player_name} · {r.title} · {r.task_status}"
                for r in tasks.itertuples()
            }
            task_id = st.selectbox("수정할 업무", list(task_labels), format_func=task_labels.get,
                                   key="edit_task_id")
            task = repo.get_task(task_id)
            with st.form(f"edit_task_{task_id}"):
                title = st.text_input("업무 제목 *", task["title"] or "")
                description = st.text_area("업무 설명", task["description"] or "", height=90)
                c1, c2, c3 = st.columns(3)
                current_due = date.fromisoformat(task["due_date"]) if task["due_date"] else None
                due_date = c1.date_input("예정일", value=current_due, format="YYYY-MM-DD")
                priority = c2.selectbox("우선순위", TASK_PRIORITIES,
                                        index=TASK_PRIORITIES.index(task["priority"]))
                status = c3.selectbox("업무 상태", TASK_STATUSES,
                                      index=TASK_STATUSES.index(task["task_status"]))
                agent = st.text_input("담당 에이전트", task["assigned_agent"] or "")
                if st.form_submit_button("변경 사항 저장", type="primary"):
                    try:
                        repo.update_task(task_id, dict(title=title, description=description, due_date=due_date,
                                                       priority=priority, task_status=status, assigned_agent=agent))
                    except ValueError as exc:
                        form_error(exc)
                    else:
                        flash("업무 정보를 수정했습니다.")
                        st.rerun()
            with st.expander("업무 삭제"):
                st.warning("삭제한 업무는 복구할 수 없습니다.")
                confirm = st.checkbox("삭제에 동의합니다.", key=f"confirm_delete_task_{task_id}")
                if st.button("업무 삭제", disabled=not confirm, key=f"delete_task_{task_id}"):
                    repo.delete_task(task_id)
                    flash("업무를 삭제했습니다.", "warning")
                    st.rerun()


if __name__ == "__main__":
    render()
