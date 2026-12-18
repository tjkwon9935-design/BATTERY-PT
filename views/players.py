"""선수 프로필과 시즌 성적 관리."""
from datetime import date

import streamlit as st

from diamond_rep import repository as repo
from diamond_rep import negotiations as ng
from diamond_rep import theme as t
from diamond_rep.constants import (
    LEAGUES, PLAYER_STATUSES, POSITIONS, STAT_RECORD_TYPES,
)
from diamond_rep.tables import contracts_table, players_table
from diamond_rep.ui import (
    empty_notice, filter_reset_button, flash, form_error, no_result_notice,
    player_fields, player_select, show_flash, show_player_portrait_gallery,
)


def render() -> None:
    def _num(default, integer=False):
        if default is None or default == "":
            return 0 if integer else 0.0
        return int(default) if integer else float(default)


    def _season_stat_fields(key: str, player: dict, record_type: str, defaults: dict | None = None) -> dict:
        """시즌별 타자/투수 기록 입력 필드. 모든 수치는 사용자가 입력한 값으로 저장한다."""
        d = defaults or {}
        c1, c2 = st.columns(2)
        with c1:
            season_year = st.number_input(
                "시즌 연도 *", min_value=1900, max_value=date.today().year + 1,
                value=int(d.get("season_year") or date.today().year), step=1, key=f"{key}_year",
            )
            league_options = list(LEAGUES)
            saved_league = d.get("league") or player.get("league") or LEAGUES[0]
            if saved_league not in league_options:
                league_options.append(saved_league)
            league = st.selectbox("리그 *", league_options, index=league_options.index(saved_league), key=f"{key}_league")
            team = st.text_input("소속 구단", d.get("team") or player.get("current_team") or "", key=f"{key}_team")
            games = st.number_input("경기 수 (G)", min_value=0, value=_num(d.get("games"), True), step=1, key=f"{key}_games")
        with c2:
            notes = st.text_input("자료 출처 / 메모", d.get("notes") or "", key=f"{key}_notes")

        result = dict(
            player_id=int(player["player_id"]), season_year=int(season_year), league=league,
            team=team, record_type=record_type, games=int(games), notes=notes,
        )

        if record_type == "타자":
            st.caption("타자 기록 · 해당 시즌의 공식 기록을 확인해 입력하세요.")
            cols = st.columns(4)
            fields = [
                ("plate_appearances", "타석 (PA)", True), ("at_bats", "타수 (AB)", True),
                ("hits", "안타 (H)", True), ("home_runs", "홈런 (HR)", True),
                ("rbi", "타점 (RBI)", True), ("walks", "볼넷 (BB)", True),
                ("strikeouts", "삼진 (SO)", True), ("stolen_bases", "도루 (SB)", True),
            ]
            for i, (field, label, integer) in enumerate(fields):
                with cols[i % 4]:
                    result[field] = st.number_input(
                        label, min_value=0, value=_num(d.get(field), integer), step=1,
                        key=f"{key}_{field}",
                    )
            rate_cols = st.columns(5)
            for i, (field, label) in enumerate([
                ("avg", "타율 (AVG)"), ("obp", "출루율 (OBP)"), ("slg", "장타율 (SLG)"), ("ops", "OPS"),
            ]):
                with rate_cols[i]:
                    result[field] = st.number_input(
                        label, min_value=0.0, max_value={"slg": 4.0, "ops": 5.0}.get(field, 1.0),
                        value=_num(d.get(field)), step=0.001, format="%.3f", key=f"{key}_{field}",
                    )
        else:
            st.caption("투수 기록 · 투구 이닝은 아웃카운트 기준으로 .0 / .1 / .2 형식을 사용합니다.")
            cols = st.columns(4)
            fields = [
                ("games_started", "선발 등판 (GS)"), ("wins", "승 (W)"),
                ("losses", "패 (L)"), ("saves", "세이브 (SV)"),
                ("holds", "홀드 (HLD)"), ("pitch_strikeouts", "탈삼진 (SO)"),
                ("pitch_walks", "볼넷 (BB)"),
            ]
            for i, (field, label) in enumerate(fields):
                with cols[i % 4]:
                    result[field] = st.number_input(
                        label, min_value=0, value=_num(d.get(field), True), step=1,
                        key=f"{key}_{field}",
                    )
            ip_cols = st.columns(2)
            with ip_cols[0]:
                result["innings_pitched"] = st.text_input(
                    "투구 이닝 (IP)", str(d.get("innings_pitched") or ""),
                    placeholder="예: 125.2", key=f"{key}_ip",
                )
            rate_cols = st.columns(2)
            with rate_cols[0]:
                result["era"] = st.number_input(
                    "평균자책점 (ERA)", min_value=0.0, value=_num(d.get("era")),
                    step=0.01, format="%.2f", key=f"{key}_era",
                )
            with rate_cols[1]:
                result["whip"] = st.number_input(
                    "WHIP", min_value=0.0, value=_num(d.get("whip")),
                    step=0.01, format="%.2f", key=f"{key}_whip",
                )
        return result



    def _key_stats(player_id: int) -> list[tuple[str, str]]:
        """가장 최근 시즌 기록의 핵심 성적만 반환한다. 기록이 없으면 빈 목록."""
        stats = repo.list_season_stats(player_id=int(player_id))
        if stats.empty:
            return []
        row = stats.sort_values("season_year", ascending=False).iloc[0]
        def fmt(value, spec):
            try:
                return spec % float(value) if value is not None and str(value) != "nan" else None
            except (TypeError, ValueError):
                return None
        if row.get("record_type") == "타자":
            pairs = [(fmt(row.get("ops"), "%.3f"), "OPS"),
                     (fmt(row.get("home_runs"), "%d"), "홈런"),
                     (fmt(row.get("rbi"), "%d"), "타점")]
        else:
            pairs = [(fmt(row.get("era"), "%.2f"), "ERA"),
                     (str(row.get("innings_pitched")) if row.get("innings_pitched") else None, "이닝"),
                     (fmt(row.get("pitch_strikeouts"), "%d"), "탈삼진")]
        return [(v, label) for v, label in pairs if v]

    t.section_title("선수 관리")
    show_flash()
    show_player_portrait_gallery()

    tab_list, tab_new, tab_edit, tab_profile = st.tabs(["선수 목록", "신규 등록", "수정 / 삭제", "상세 프로필"])

    # ------------------------------------------------------------ 목록
    with tab_list:
        f1, f2, f3, f4 = st.columns([2, 2, 2, 1])
        search = f1.text_input("검색 (이름 · 구단 · 담당자)", key="pl_search")
        statuses = f2.multiselect("관리 상태", PLAYER_STATUSES, placeholder="전체", key="pl_status")
        position = f3.selectbox("포지션", POSITIONS, index=None, placeholder="전체", key="pl_pos")
        with f4:
            st.write("")
            filter_reset_button({"pl_search": "", "pl_status": [], "pl_pos": None}, key="pl_reset")
        df = repo.list_players(search, statuses, position)
        t.section_title("소속 선수", f"총 {len(df)}명 표시")
        if df.empty:
            if search or statuses or position:
                no_result_notice("선수가")
            else:
                empty_notice("등록된 선수가 없습니다. '신규 등록' 탭에서 선수를 추가하세요.")
        else:
            cards = []
            for row in t.records(df):
                age = t.age_from_birth(row.get("birth_date"))
                meta = " · ".join(x for x in (row.get("position"), row.get("current_team"), age) if x)
                cards.append(dict(
                    name=row.get("name"), portrait_key=row.get("portrait_key"), meta=meta,
                    stats=_key_stats(int(row["player_id"])),
                    status=row.get("agency_status"), agent=row.get("assigned_agent"),
                ))
            t.player_card_grid(cards)

    # ------------------------------------------------------------ 등록
    with tab_new:
        with st.form("new_player", clear_on_submit=True):
            data = player_fields("new_player")
            if st.form_submit_button("선수 등록", type="primary"):
                try:
                    pid = repo.add_player(data)
                except ValueError as e:
                    form_error(e)
                else:
                    flash(f"'{data['name']}' 선수를 등록했습니다. (ID {pid})")
                    st.rerun()

    # ------------------------------------------------------------ 수정/삭제
    with tab_edit:
        pid = player_select("수정할 선수", key="edit_pid")
        player = repo.get_player(pid)
        with st.form(f"edit_player_{pid}"):
            data = player_fields(f"edit_{pid}", player)
            if st.form_submit_button("변경 사항 저장", type="primary"):
                try:
                    repo.update_player(pid, data)
                except ValueError as e:
                    form_error(e)
                else:
                    flash("선수 정보를 수정했습니다.")
                    st.rerun()

        with st.expander("선수 삭제"):
            st.warning("삭제하면 해당 선수의 계약, 활동, 업무 및 시즌 기록도 함께 삭제되며 되돌릴 수 없습니다.")
            confirm = st.checkbox("삭제에 동의합니다.", key=f"confirm_del_{pid}")
            if st.button("선수 삭제", disabled=not confirm, key=f"del_{pid}"):
                repo.delete_player(pid)
                flash(f"'{player['name']}' 선수를 삭제했습니다.", "warning")
                st.rerun()

    # ------------------------------------------------------------ 프로필
    with tab_profile:
        pid = player_select("선수 선택", key="profile_pid")
        p = repo.get_player(pid)
        sub = " · ".join(x for x in (p["position"], p["current_team"], p["league"]) if x) or "소속 정보 없음"
        original_name_line = (
            f'<p>원어 이름: {t.esc(p["original_name"])}</p>'
            if p.get("original_name") and p["original_name"] != p["name"] else ""
        )
        agent_line = f'담당 {p["assigned_agent"]}' if p.get("assigned_agent") else None
        hero_sub = " · ".join(x for x in (sub, agent_line) if x)
        t.hero_header(p["name"], p.get("portrait_key"), hero_sub,
                      badge_html=t.player_status_badge(p["agency_status"]))
        if original_name_line:
            t.note(f"원어 이름: {p['original_name']}")
        link1, link2, link3 = st.columns(3)
        with link1:
            t.safe_page_link("views/business_management.py", label="계약 및 사업 관리로 이동", icon=":material/handshake:")
        with link2:
            t.safe_page_link("views/work_management.py", label="업무 관리로 이동", icon=":material/calendar_month:")
        with link3:
            t.safe_page_link("views/player_analysis.py", label="선수 분석으로 이동", icon=":material/monitoring:")

        profile_overview, profile_stats = st.tabs(["개요", "시즌 성적"])

        with profile_overview:
            age = t.age_from_birth(p["birth_date"])
            height = f'{float(p["height_cm"]):g}' if p.get("height_cm") is not None else "-"
            weight = f'{float(p["weight_kg"]):g}' if p.get("weight_kg") is not None else "-"
            basic = t.info_grid([
                ("생년월일", t.esc(t.fmt_date(p["birth_date"])) + (f" ({age})" if age else "")),
                ("국적", t.esc(p["nationality"]) or "-"),
                ("투타 유형", t.esc(" ".join(x for x in (p["throws"], p["bats"]) if x)) or "-"),
                ("신체 정보", f'{t.esc(height)} cm / {t.esc(weight)} kg'),
                ("담당 에이전트", t.esc(p["assigned_agent"]) or "미지정"),
            ])
            career = f'<div class="dr-note">{t.esc(p["career"]) or "등록된 경력이 없습니다."}</div>'
            if t.has_value(p["notes"]):
                career += f'<div class="dr-callout" style="margin-top:12px"><span>{t.esc(p["notes"])}</span></div>'
            c1, c2 = st.columns(2, gap="large")
            with c1:
                t.card("선수 기본 정보", basic)
            with c2:
                t.card("커리어 정보", career)

            player_contracts = repo.list_contracts(player_id=pid)
            player_tasks = repo.list_tasks(player_id=pid)
            active_tasks = player_tasks[player_tasks["task_status"] != "완료"] if not player_tasks.empty else player_tasks
            player_negotiations = ng.list_negotiations(player_id=int(pid))
            active_negotiations = (
                player_negotiations[player_negotiations["status"].isin(ng.OPEN_STATUSES)]
                if not player_negotiations.empty else player_negotiations
            )
            player_sponsorships = repo.list_sponsorship_deals(player_id=int(pid))
            valuation_history = repo.list_player_valuations(player_id=int(pid))
            ai_report_history = repo.list_ai_player_reports(player_id=int(pid), limit=5)
            t.kpi_row([
                dict(label="등록 계약", value=len(player_contracts), icon="description", tone="info"),
                dict(label="진행·보류 협상", value=len(active_negotiations), icon="handshake", tone="warning"),
                dict(label="스폰서십", value=len(player_sponsorships), icon="campaign", tone="info"),
                dict(label="미완료 업무", value=len(active_tasks), icon="task_alt", tone="warning"),
            ])
            # mixed 시안: 성적 · 계약/협상 · 업무/활동 3열 요약 카드
            summary_cols = st.columns(3, gap="large")
            with summary_cols[0]:
                key_stats = _key_stats(int(pid))
                body = t.stat_strip(key_stats) if key_stats else '<div class="dr-empty-inline">등록된 시즌 성적이 없습니다.</div>'
                season_rows = repo.list_season_stats(player_id=int(pid))
                season_label = (
                    f"{int(season_rows['season_year'].max())}시즌 최근 기록" if not season_rows.empty else None)
                t.card("시즌 성적", body, subtitle=season_label)
            with summary_cols[1]:
                deals = []
                for row in t.records(active_negotiations.head(2)):
                    deals.append(t.deal_card(
                        row.get("club_name"), None, f"{row.get('status')} · 담당 {row.get('assigned_agent') or '미지정'}",
                        t.fmt_money(row.get("target_amount"), row.get("currency")) if row.get("target_amount") else None,
                        cond="구단 협상 진행 중" if row.get("status") == "진행 중" else "구단 협상 보류",
                    ))
                if not deals:
                    deals.append('<div class="dr-empty-inline">진행 중인 구단 협상이 없습니다.</div>')
                t.card("계약 · 협상", "".join(deals))
            with summary_cols[2]:
                task_items = "".join(
                    t.feed_item("task_alt", row.get("title"), None,
                                t.fmt_date(row.get("due_date")), row.get("assigned_agent"))
                    for row in t.records(active_tasks.head(3))
                )
                t.card("예정 업무", task_items or '<div class="dr-empty-inline">예정된 업무가 없습니다.</div>')

            t.section_title("계약 요약")
            contracts_table(player_contracts, show_player=False)

            st.write("")
            t.section_title("구단 협상 이력", f"총 {len(player_negotiations)}건")
            if player_negotiations.empty:
                empty_notice("등록된 구단 협상 이력이 없습니다. 계약 및 사업 관리의 구단 협상에서 협상을 등록하세요.")
            else:
                t.table(t.records(player_negotiations), [
                    ("협상 구단", "club_name"),
                    ("진행 상태", lambda r: t.badge(
                        r["status"], "success" if r["status"] == "계약 성사" else "warning" if r["status"] in ng.OPEN_STATUSES else "muted"
                    )),
                    ("시작일", lambda r: t.fmt_date(r["start_date"])),
                    ("가치평가 기준", lambda r: t.fmt_money(r["valuation_base"], r["currency"])),
                    ("최종 연봉", lambda r: t.fmt_money(r["final_amount"], r["currency"])),
                ])

            st.write("")
            t.section_title("스폰서십 이력", f"총 {len(player_sponsorships)}건")
            if player_sponsorships.empty:
                empty_notice("등록된 광고·후원 계약이 없습니다. 계약 및 사업 관리의 스폰서십에서 등록하세요.")
            else:
                t.table(t.records(player_sponsorships), [
                    ("기업", "sponsor_name"), ("계약명", "deal_title"),
                    ("상태", lambda r: t.badge(r["deal_status"], "success" if r["deal_status"] in ("체결", "완료") else "info")),
                    ("종료일", lambda r: t.fmt_date(r["end_date"])),
                    ("금액", lambda r: t.fmt_money(r["deal_amount"], r["currency"])),
                ])

            if not valuation_history.empty:
                latest_valuation = valuation_history.iloc[0]
                t.section_title("최근 시장 가치 평가")
                t.note(
                    f"{int(latest_valuation['season_year'])}시즌 · {latest_valuation['role_group']} · "
                    f"자료 {int(latest_valuation['comparable_count'])}건 · {latest_valuation['confidence_label']}"
                )
                v1, v2, v3 = st.columns(3)
                v1.metric("추정 하한", t.fmt_money(latest_valuation["estimate_low"], latest_valuation["currency"]))
                v2.metric("기준 추정", t.fmt_money(latest_valuation["estimate_base"], latest_valuation["currency"]))
                v3.metric("추정 상한", t.fmt_money(latest_valuation["estimate_high"], latest_valuation["currency"]))

            if not ai_report_history.empty:
                t.section_title("최근 AI 보고서", f"최근 {len(ai_report_history)}건")
                t.table(t.records(ai_report_history), [
                    ("작성일시", lambda r: str(r["created_at"])[:16]),
                    ("보고서", "report_title"),
                    ("AI 제공자", lambda r: t.badge(r["provider"], "info")),
                    ("모델", "model"),
                ])
                t.note("보고서 본문과 근거는 선수 분석 > AI 분석 보고서 탭의 이전 보고서에서 확인할 수 있습니다.")

            st.write("")
            t.section_title("미완료 업무")
            if active_tasks.empty:
                empty_notice("등록된 미완료 업무가 없습니다. 업무 관리에서 새 업무를 등록하세요.")
            else:
                t.table(t.records(active_tasks), [
                    ("업무", "title"), ("예정일", lambda r: t.fmt_date(r["due_date"])),
                    ("우선순위", "priority"), ("상태", "task_status"), ("담당자", "assigned_agent"),
                ])

            st.write("")
            acts = t.records(repo.list_activities(player_id=pid, limit=10))
            items = "".join(
                t.feed_item(t.ACTIVITY_ICONS.get(r["activity_type"], "edit_note"), r["activity_type"],
                            r["description"], t.fmt_date(r["activity_date"]), r["assigned_agent"])
                for r in acts)
            t.card("최근 활동 이력", items or '<div class="dr-empty-inline">기록된 활동이 없습니다.</div>')

        with profile_stats:
            st.caption("시즌별 공식 기록을 직접 입력하고 관리합니다. 기록 출처를 함께 남기는 것을 권장합니다.")
            add_type = st.radio("등록할 기록 유형", STAT_RECORD_TYPES, horizontal=True, key=f"stat_add_type_{pid}")
            with st.form(f"add_season_stat_{pid}", clear_on_submit=True):
                stat_data = _season_stat_fields(f"stat_new_{pid}", p, add_type)
                if st.form_submit_button("시즌 기록 등록", type="primary"):
                    try:
                        repo.add_season_stat(stat_data)
                    except ValueError as e:
                        form_error(e)
                    else:
                        flash("시즌 기록을 등록했습니다.")
                        st.rerun()

            stats = repo.list_season_stats(player_id=pid)
            t.section_title("등록된 시즌 기록", f"총 {len(stats)}건")
            if stats.empty:
                empty_notice("등록된 시즌 기록이 없습니다. 위 입력 폼에서 시즌 기록을 등록하세요.")
            for record_type in STAT_RECORD_TYPES:
                subset = stats[stats["record_type"] == record_type] if not stats.empty else stats
                if subset.empty:
                    continue
                st.markdown(f"**{record_type} 기록**")
                columns = (["season_year", "league", "team", "games", "plate_appearances", "at_bats", "hits",
                            "home_runs", "rbi", "walks", "strikeouts", "stolen_bases", "avg", "obp", "slg", "ops", "data_source"]
                           if record_type == "타자" else
                           ["season_year", "league", "team", "games", "games_started", "innings_pitched", "wins",
                            "losses", "saves", "holds", "pitch_strikeouts", "pitch_walks", "era", "whip", "data_source"])
                labels = {
                    "season_year": "시즌", "league": "리그", "team": "구단", "games": "G",
                    "plate_appearances": "PA", "at_bats": "AB", "hits": "H", "home_runs": "HR",
                    "rbi": "RBI", "walks": "BB", "strikeouts": "SO", "stolen_bases": "SB",
                    "avg": "AVG", "obp": "OBP", "slg": "SLG", "ops": "OPS",
                    "games_started": "GS", "innings_pitched": "IP", "wins": "W", "losses": "L",
                    "saves": "SV", "holds": "HLD", "pitch_strikeouts": "SO", "pitch_walks": "BB",
                    "era": "ERA", "whip": "WHIP", "data_source": "데이터 출처",
                }
                show = subset[columns].copy()
                show["data_source"] = show["data_source"].map({
                    "manual": "수동 입력",
                    "demo_seed_v052": "기본 데모 자료",
                    "legacy_external": "이전 버전 외부 기록(읽기 전용)",
                    "mlb_stats_api": "이전 버전 외부 기록(읽기 전용)",
                }).fillna(show["data_source"])
                show = show.rename(columns=labels)
                t.df_table(show)

            if not stats.empty:
                stat_options = {int(r.stat_id): f"{r.season_year} · {r.league} · {r.team or '-'} · {r.record_type}"
                                for r in stats.itertuples()}
                selected_stat = st.selectbox("수정 또는 삭제할 기록", list(stat_options),
                                             format_func=lambda x: stat_options[x], key=f"stat_select_{pid}")
                current_stat = repo.get_season_stat(selected_stat)
                with st.expander("선택한 시즌 기록 수정"):
                    with st.form(f"edit_season_stat_{pid}_{selected_stat}"):
                        edit_data = _season_stat_fields(f"stat_edit_{pid}_{selected_stat}", p,
                                                        current_stat["record_type"], current_stat)
                        if st.form_submit_button("시즌 기록 변경 저장", type="primary"):
                            try:
                                repo.update_season_stat(selected_stat, edit_data)
                            except ValueError as e:
                                form_error(e)
                            else:
                                flash("시즌 기록을 수정했습니다.")
                                st.rerun()
                if st.button("선택한 시즌 기록 삭제", key=f"delete_stat_{pid}_{selected_stat}"):
                    repo.delete_season_stat(selected_stat)
                    flash("시즌 기록을 삭제했습니다.", "warning")
                    st.rerun()

