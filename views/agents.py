"""에이전트 디렉터리 및 담당자 관리."""
from datetime import date, timedelta

import streamlit as st

from diamond_rep import negotiations as ng
from diamond_rep import repository as repo
from diamond_rep import theme as t
from diamond_rep.agent_portraits import (
    AGENT_PORTRAIT_KEYS,
    AGENT_PORTRAIT_LABELS,
    agent_portrait_path,
)
from diamond_rep.constants import AGENT_CERTIFICATION_STATUSES, AGENT_STATUSES, EXPIRING_DAYS
from diamond_rep.ui import (
    empty_notice, filter_reset_button, flash, form_error, no_result_notice,
    required_hint, show_flash,
)


def render() -> None:
    t.section_title("에이전트 관리", "에이전시 담당자 정보와 선수 배정 현황을 관리합니다.")
    show_flash()


    def _portrait_label(value):
        return "자동 배정 / 사진 없음" if value is None else AGENT_PORTRAIT_LABELS[value]


    tab_list, tab_profile, tab_new, tab_edit, tab_cert = st.tabs([
        "에이전트 목록", "상세 프로필", "신규 등록", "정보 수정 / 삭제", "자격·인증 관리",
    ])

    with tab_list:
        f1, f2, f3 = st.columns([3, 1, 1])
        search = f1.text_input("검색 (이름 · 전문 분야 · 인증 기관)", key="agent_search")
        status = f2.selectbox("활동 상태", [None, *AGENT_STATUSES], format_func=lambda x: "전체" if x is None else x, key="agent_status_filter")
        with f3:
            st.write("")
            filter_reset_button({"agent_search": "", "agent_status_filter": None}, key="agent_reset")
        df = repo.list_agents(search, status)
        t.section_title("에이전트 디렉터리", f"총 {len(df)}명")
        if df.empty:
            if search or status:
                no_result_notice("에이전트가")
            else:
                empty_notice("등록된 에이전트가 없습니다. '신규 등록' 탭에서 담당자를 추가하세요.")
        else:
            # 프로필 사진이 있는 담당자는 사진과 주요 업무 지표를 카드로 보여준다.
            for start in range(0, len(df), 2):
                row_cols = st.columns(2)
                for col, row in zip(row_cols, df.iloc[start:start + 2].to_dict("records")):
                    with col:
                        with st.container(border=True):
                            photo_col, detail_col = st.columns([1, 2.6], vertical_alignment="center")
                            photo = agent_portrait_path(row.get("portrait_key"))
                            if photo:
                                photo_col.image(str(photo), width=116)
                            else:
                                photo_col.markdown(
                                    '<div style="width:116px;height:116px;border-radius:12px;'
                                    'background:linear-gradient(135deg,#123B2A,#1E7A46);display:flex;align-items:center;'
                                    'justify-content:center;font-size:30px;font-weight:800;color:#F3EDE0;border-radius:50%;">'
                                    f'{(row.get("name") or "?")[:1]}</div>',
                                    unsafe_allow_html=True,
                                )
                            with detail_col:
                                st.markdown(f"### {row['name']}")
                                st.caption(row.get("specialties") or "전문 분야 미등록")
                                st.caption(f"{row.get('email') or '이메일 미등록'}")
                                st.caption(f"{row.get('phone') or '연락처 미등록'}")
                                certification_rows = repo.list_agent_certifications(int(row["agent_id"]))
                                st.caption(
                                    f"활동: {row.get('agent_status') or '-'} · "
                                    f"등록 인증 이력: {len(certification_rows)}건"
                                )
                            metric1, metric2 = st.columns(2)
                            metric1.metric("담당 선수", int(row.get("player_count") or 0))
                            metric2.metric("미완료 업무", int(row.get("open_task_count") or 0))
                            if row.get("certification_body") or row.get("certification_id"):
                                st.caption(
                                    "기본 인증 참고 정보: "
                                    f"{row.get('certification_body') or '기관 미기재'} · "
                                    f"{row.get('certification_id') or '번호 미기재'}"
                                )
                            with st.expander("자격·인증 정보 및 활동 이력"):
                                certs = repo.list_agent_certifications(int(row["agent_id"]))
                                if certs.empty:
                                    st.caption("별도 등록된 자격·인증 이력이 없습니다.")
                                else:
                                    for cert in certs.to_dict("records"):
                                        st.markdown(f"**{cert['certification_name']}**")
                                        st.caption(
                                            f"{cert['issuing_organization']} · {cert.get('certification_number') or '번호 미기재'} · "
                                            f"취득 {cert.get('issued_at') or '-'} · 만료 {cert.get('expires_at') or '기한 없음'} · "
                                            f"상태 {cert.get('certification_status') or '-'}"
                                        )
                                        if cert.get("notes"):
                                            st.caption(cert["notes"])
                                agent_activities = repo.list_activities(limit=20, assigned_agent=str(row["name"]))
                                st.markdown("**최근 담당 활동**")
                                if agent_activities.empty:
                                    st.caption("등록된 활동 기록이 없습니다.")
                                else:
                                    activity_display = agent_activities[[
                                        "activity_date", "activity_type", "player_name", "description", "next_action",
                                    ]].copy()
                                    activity_display.columns = ["날짜", "유형", "관련 선수", "활동 내용", "후속 업무"]
                                    t.df_table(activity_display)
            st.caption("프로필과 인증·활동 기록에는 실제 자료와 포트폴리오 시연용 가상 자료가 함께 표시될 수 있습니다. 각 기록의 출처와 데모 표시를 확인하세요.")

    with tab_profile:
        agents_all = repo.list_agents()
        if agents_all.empty:
            empty_notice("등록된 에이전트가 없습니다. '신규 등록' 탭에서 담당자를 추가하세요.")
        else:
            labels = {int(r.agent_id): f"{r.name} · 담당 선수 {int(r.player_count)}명" for r in agents_all.itertuples()}
            profile_agent_id = st.selectbox(
                "에이전트 선택", list(labels), format_func=labels.get, key="profile_agent_id")
            agent = repo.get_agent(int(profile_agent_id))
            agent_name = str(agent["name"])

            # 시안 C: 데이터 조회는 기존 담당자 이름 관계 그대로, 배치만 히어로+2열 카드로 바꾼다.
            agent_players = repo.list_players(assigned_agent=agent_name)
            agent_contracts = repo.list_contracts(assigned_agent=agent_name)
            agent_negotiations = ng.list_negotiations(assigned_agent=agent_name)
            open_negotiations = (
                agent_negotiations[agent_negotiations["status"].isin(ng.OPEN_STATUSES)]
                if not agent_negotiations.empty else agent_negotiations)
            agent_tasks = repo.list_tasks(assigned_agent=agent_name)
            open_tasks = agent_tasks[agent_tasks["task_status"] != "완료"] if not agent_tasks.empty else agent_tasks
            work = repo.agent_work_summary(agent_name)
            agent_activities = repo.list_activities(limit=10, assigned_agent=agent_name)

            cert_status = agent.get("certification_status") or "미등록"
            cert_tone = ("success" if cert_status == "인증 정보 등록"
                         else "warning" if cert_status in ("심사 중", "만료 정보 등록")
                         else "muted")
            t.agent_hero_header(
                agent_name,
                agent.get("portrait_key"),
                t.badge(cert_status, cert_tone),
                " · ".join((
                    f"전문 분야 · {agent.get('specialties') or '미등록'}",
                    agent.get("agent_status") or "활동 상태 미등록",
                )),
                " · ".join((
                    agent.get("email") or "이메일 미등록",
                    agent.get("phone") or "연락처 미등록",
                )),
                t.agent_profile_stats(len(agent_players), len(open_negotiations), work),
            )
            link1, link2, link3 = st.columns(3)
            with link1:
                t.safe_page_link("views/business_management.py", label="계약 및 사업 관리로 이동", icon=":material/handshake:")
            with link2:
                t.safe_page_link("views/work_management.py", label="업무 관리로 이동", icon=":material/calendar_month:")
            with link3:
                t.safe_page_link("views/player_analysis.py", label="선수 분석으로 이동", icon=":material/monitoring:")

            contracts_by_player: dict[int, list[dict]] = {}
            for row in t.records(agent_contracts):
                contracts_by_player.setdefault(int(row["player_id"]), []).append(row)

            left_col, right_col = st.columns([1.2, 1], gap="large")
            with left_col:
                if agent_players.empty:
                    player_body = t.profile_empty(
                        "담당 선수가 없습니다. 선수 관리에서 선수의 담당 에이전트를 지정하세요.")
                else:
                    player_body = "".join(
                        t.profile_row(
                            t.avatar(r["name"], r.get("portrait_key")),
                            r["name"],
                            " · ".join(x for x in (
                                r.get("position") or "포지션 미등록",
                                r.get("current_team") or "소속 미등록",
                                r.get("league"),
                            ) if x),
                            t.badge(*t.player_contract_badge(
                                contracts_by_player.get(int(r["player_id"]), []),
                                r.get("agency_status"))),
                        )
                        for r in t.records(agent_players))
                t.profile_card("담당 선수", player_body, subtitle=f"총 {len(agent_players)}명")

                if agent_contracts.empty:
                    contract_body = t.profile_empty(
                        "담당 선수의 등록된 계약이 없습니다. 계약 및 사업 관리에서 계약을 등록하세요.")
                else:
                    def _contract_row(r):
                        expiring = (
                            r.get("contract_status") == "체결" and t.has_value(r.get("end_date"))
                            and date.today().isoformat() <= str(r["end_date"])
                            <= (date.today() + timedelta(days=EXPIRING_DAYS)).isoformat())
                        badges = t.contract_badge(r["contract_status"])
                        if expiring:
                            badges += " " + t.badge("만료 임박", "warning")
                        return t.profile_row(
                            t.avatar(r["player_name"], r.get("portrait_key")),
                            f'{r["player_name"]} · {r.get("counterparty") or "상대 미기재"}',
                            " · ".join((
                                r.get("contract_type") or "계약 유형 미기재",
                                f'{t.fmt_date(r.get("start_date"))} ~ {t.fmt_date(r.get("end_date"))}',
                                t.fmt_money(r.get("contract_amount"), r.get("currency")),
                            )),
                            badges,
                        )
                    contract_body = "".join(_contract_row(r) for r in t.records(agent_contracts))
                t.profile_card("관련 계약", contract_body,
                               subtitle=f"담당 선수의 계약 총 {len(agent_contracts)}건")

                if agent_negotiations.empty:
                    negotiation_body = t.profile_empty(
                        "담당 협상이 없습니다. 계약 및 사업 관리의 구단 협상에서 담당자를 지정하세요.")
                else:
                    negotiation_body = "".join(
                        t.profile_row(
                            t.avatar(r["player_name"], r.get("portrait_key")),
                            f'{r["player_name"]} · {r.get("club_name") or "구단 미기재"}',
                            " · ".join((
                                f'시작 {t.fmt_date(r.get("start_date"))}',
                                "목표 " + (t.fmt_money(r["target_amount"], r["currency"])
                                           if r.get("target_amount") else "-"),
                            )),
                            t.badge(r["status"],
                                    "success" if r["status"] == "계약 성사"
                                    else "warning" if r["status"] in ng.OPEN_STATUSES
                                    else "muted"),
                        )
                        for r in t.records(agent_negotiations))
                t.profile_card(
                    "협상 진행 현황", negotiation_body,
                    subtitle=f"총 {len(agent_negotiations)}건 · 진행·보류 {len(open_negotiations)}건")

            with right_col:
                t.profile_card(
                    "업무 처리 현황", t.work_bar_rows(work),
                    subtitle=(f'담당 업무 총 {work["total"]}건 기준 · '
                              "기한 지남은 미완료에 포함돼요"))

                if open_tasks.empty:
                    task_body = t.profile_empty(
                        "진행 중인 업무가 없습니다. 업무 관리에서 새 업무를 등록하세요.")
                else:
                    def _task_row(r):
                        overdue = (t.has_value(r.get("due_date"))
                                   and str(r["due_date"]) < date.today().isoformat())
                        return t.profile_row(
                            t.avatar(r["player_name"]),
                            r["title"],
                            " · ".join(x for x in (
                                r.get("player_name"),
                                f'예정 {t.fmt_date(r.get("due_date"))}',
                                r.get("priority"),
                            ) if x),
                            t.badge("기한 지남", "danger") if overdue
                            else t.badge(r["task_status"], "info"),
                        )
                    task_body = "".join(_task_row(r) for r in t.records(open_tasks))
                t.profile_card("진행 중 업무", task_body, subtitle=f"미완료 {len(open_tasks)}건")

                if agent_activities.empty:
                    activity_body = t.profile_empty("기록된 활동이 없습니다.")
                else:
                    activity_body = t.activity_timeline([
                        dict(
                            title=f'{r["activity_type"]} · {r["player_name"]}',
                            meta=" · ".join(x for x in (
                                t.fmt_date(r["activity_date"]), r.get("assigned_agent")) if x),
                            desc=r.get("description"),
                        )
                        for r in t.records(agent_activities)])
                t.profile_card("최근 활동 기록", activity_body)


    with tab_new:
        with st.form("new_agent", clear_on_submit=True):
            required_hint()
            c1, c2 = st.columns(2)
            with c1:
                name = st.text_input("이름 *")
                email = st.text_input("이메일")
                phone = st.text_input("연락처")
                specialties = st.text_input("전문 분야", placeholder="예: KBO, 해외 진출, 투수")
            with c2:
                certification_body = st.text_input("인증 기관 (선택)", placeholder="예: 관련 선수 대리인 인증 기관")
                certification_id = st.text_input("인증 번호 (선택)")
                certification_status = st.selectbox("인증 정보 상태", AGENT_CERTIFICATION_STATUSES)
                agent_status = st.selectbox("활동 상태", AGENT_STATUSES)
            portrait_key = st.selectbox(
                "프로필 사진", [None, *AGENT_PORTRAIT_KEYS], format_func=_portrait_label,
                help="오세준·한지민은 사진을 선택하지 않아도 이름에 맞춰 자동 배정됩니다.",
            )
            notes = st.text_area("메모")
            if st.form_submit_button("에이전트 등록", type="primary"):
                try:
                    agent_id = repo.add_agent(dict(name=name, email=email, phone=phone, specialties=specialties,
                        certification_body=certification_body, certification_id=certification_id,
                        certification_status=certification_status, agent_status=agent_status,
                        portrait_key=portrait_key, notes=notes))
                except ValueError as e:
                    form_error(e)
                else:
                    flash(f"에이전트 '{name}'을(를) 등록했습니다. (ID {agent_id})")
                    st.rerun()

    with tab_edit:
        df = repo.list_agents()
        if df.empty:
            st.info("수정할 에이전트가 없습니다.")
        else:
            labels = {int(r.agent_id): f"{r.name} · 담당 선수 {int(r.player_count)}명" for r in df.itertuples()}
            agent_id = st.selectbox("수정할 에이전트", list(labels), format_func=labels.get, key="edit_agent_id")
            agent = repo.get_agent(agent_id)
            current_photo = agent_portrait_path(agent.get("portrait_key"))
            if current_photo:
                st.image(str(current_photo), width=132, caption=f"{agent['name']} 프로필")
            with st.form(f"edit_agent_{agent_id}"):
                c1, c2 = st.columns(2)
                with c1:
                    name = st.text_input("이름 *", agent.get("name") or "")
                    email = st.text_input("이메일", agent.get("email") or "")
                    phone = st.text_input("연락처", agent.get("phone") or "")
                    specialties = st.text_input("전문 분야", agent.get("specialties") or "")
                with c2:
                    certification_body = st.text_input("인증 기관", agent.get("certification_body") or "")
                    certification_id = st.text_input("인증 번호", agent.get("certification_id") or "")
                    certification_status = st.selectbox("인증 정보 상태", AGENT_CERTIFICATION_STATUSES,
                        index=AGENT_CERTIFICATION_STATUSES.index(agent["certification_status"]) if agent["certification_status"] in AGENT_CERTIFICATION_STATUSES else 0)
                    agent_status = st.selectbox("활동 상태", AGENT_STATUSES,
                        index=AGENT_STATUSES.index(agent["agent_status"]) if agent["agent_status"] in AGENT_STATUSES else 0)
                current_key = agent.get("portrait_key")
                photo_options = [None, *AGENT_PORTRAIT_KEYS]
                photo_index = photo_options.index(current_key) if current_key in photo_options else 0
                portrait_key = st.selectbox("프로필 사진", photo_options, index=photo_index, format_func=_portrait_label)
                notes = st.text_area("메모", agent.get("notes") or "")
                if st.form_submit_button("변경 사항 저장", type="primary"):
                    try:
                        repo.update_agent(agent_id, dict(name=name, email=email, phone=phone, specialties=specialties,
                            certification_body=certification_body, certification_id=certification_id,
                            certification_status=certification_status, agent_status=agent_status,
                            portrait_key=portrait_key, notes=notes))
                    except ValueError as e:
                        form_error(e)
                    else:
                        flash("에이전트 정보를 수정했습니다. 담당 선수와 업무의 이름 참조도 함께 갱신했습니다.")
                        st.rerun()
            with st.expander("에이전트 삭제"):
                st.warning("선수·활동·업무에 담당자로 지정된 에이전트는 연결을 먼저 변경해야 삭제할 수 있습니다.")
                confirm = st.checkbox("삭제에 동의합니다.", key=f"confirm_agent_delete_{agent_id}")
                if st.button("에이전트 삭제", disabled=not confirm, key=f"delete_agent_{agent_id}"):
                    try:
                        repo.delete_agent(agent_id)
                    except ValueError as e:
                        form_error(e)
                    else:
                        flash("에이전트를 삭제했습니다.", "warning")
                        st.rerun()


    with tab_cert:
        t.section_title("에이전트 자격·인증 이력", "교육 수료, 자격 및 인증 정보를 에이전트별로 관리합니다.")
        agents_for_cert = repo.list_agents()
        if agents_for_cert.empty:
            st.info("먼저 에이전트를 등록하세요.")
        else:
            agent_options = agents_for_cert["agent_id"].astype(int).tolist()
            selected_agent_id = st.selectbox(
                "대상 에이전트", agent_options,
                format_func=lambda value: str(agents_for_cert.loc[
                    agents_for_cert["agent_id"] == value, "name"
                ].iloc[0]),
                key="cert_target_agent",
            )
            selected_agent = repo.get_agent(int(selected_agent_id))
            with st.form("new_agent_certification", clear_on_submit=True):
                c1, c2 = st.columns(2)
                cert_name = c1.text_input("자격·인증 또는 교육 과정명 *")
                issuer = c2.text_input("발급·운영 기관 *")
                c3, c4 = st.columns(2)
                cert_number = c3.text_input("인증 번호 (선택)")
                cert_status = c4.selectbox("상태", ["등록", "심사 중", "만료", "가상 데모"])
                c5, c6 = st.columns(2)
                issued_at = c5.date_input("취득일", value=date.today())
                expires_at = c6.date_input("만료일", value=date.today() + timedelta(days=365 * 3))
                cert_notes = st.text_area("비고")
                if st.form_submit_button("인증 이력 등록", type="primary"):
                    try:
                        repo.add_agent_certification({
                            "agent_id": int(selected_agent_id),
                            "certification_name": cert_name,
                            "issuing_organization": issuer,
                            "certification_number": cert_number,
                            "issued_at": issued_at,
                            "expires_at": expires_at,
                            "certification_status": cert_status,
                            "notes": cert_notes,
                        })
                    except ValueError as e:
                        form_error(e)
                    else:
                        flash(f"{selected_agent['name']} 에이전트의 인증 이력을 등록했습니다.")
                        st.rerun()

            certs = repo.list_agent_certifications(int(selected_agent_id))
            t.section_title("등록된 인증 이력")
            if certs.empty:
                st.info("등록된 인증 정보가 없습니다.")
            else:
                display = certs[[
                    "certification_name", "issuing_organization", "certification_number",
                    "issued_at", "expires_at", "certification_status", "notes",
                ]].copy()
                display.columns = ["명칭", "기관", "인증 번호", "취득일", "만료일", "상태", "비고"]
                t.df_table(display)
                with st.expander("인증 이력 삭제"):
                    choices = certs["agent_certification_id"].astype(int).tolist()
                    delete_cert_id = st.selectbox(
                        "삭제할 인증", choices,
                        format_func=lambda value: str(certs.loc[
                            certs["agent_certification_id"] == value, "certification_name"
                        ].iloc[0]),
                        key="delete_agent_cert_id",
                    )
                    confirm = st.checkbox("선택한 인증 이력을 삭제합니다.", key="confirm_agent_cert_delete")
                    if st.button("인증 이력 삭제", disabled=not confirm, key="delete_agent_cert_button"):
                        repo.delete_agent_certification(int(delete_cert_id))
                        flash("인증 이력을 삭제했습니다.", "warning")
                        st.rerun()



if __name__ == "__main__":
    render()
