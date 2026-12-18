"""v0.6.1.1 자동 모델 전환 및 서술형 선수 비교 분석이 포함된 AI 분석 보고서."""
from __future__ import annotations

import json
import pandas as pd
import streamlit as st

from diamond_rep import ai_reports
from diamond_rep import repository as repo
from diamond_rep import theme as t
from diamond_rep import valuation
from diamond_rep import league_averages
from diamond_rep import analysis_roster
from diamond_rep.demo_mode import AI_DISABLED_MESSAGE, ai_enabled
from views import ai_report_ui


def render() -> None:
    t.section_title(
        "AI 선수 분석 보고서",
        "선수 기록과 계약 비교자료를 바탕으로 분석 내용을 쉽게 정리합니다.",
    )
    ai_report_ui.principle_card()
    t.note("분석 대상은 에이전시 기본 관리 선수로 제한됩니다. AI가 기록이나 계약금액을 새로 계산하거나 실제 시장가격을 추정하지 않습니다.")
    if not ai_enabled():
        st.info(AI_DISABLED_MESSAGE)
        return


    def _configured_key(provider: str) -> str:
        env_key = ai_reports.provider_key_from_environment(provider)
        secret_name = "GEMINI_API_KEY" if provider == "Gemini" else "GROQ_API_KEY"
        try:
            secret_key = str(st.secrets.get(secret_name, "") or "")
        except Exception:
            secret_key = ""
        return env_key or secret_key


    all_stats = repo.list_season_stats()
    if all_stats.empty:
        st.warning("보고서를 만들 선수 시즌 기록이 없습니다. 선수 데이터에서 기록을 등록해 주세요.")
        t.safe_page_link("views/agency_management.py", label="에이전시 관리로 이동", icon=":material/database:")
        return

    players = analysis_roster.filter_analysis_players(repo.list_players())
    if players.empty:
        st.warning("등록된 선수가 없습니다.")
        return

    stats = all_stats.merge(
        players[["player_id", "name"]].rename(columns={"name": "display_name"}),
        on="player_id", how="inner",
    )
    source_names = {
        "demo_seed_v052": "기본 데모 데이터",
        "demo_seed_v086": "v0.8.6 데모 데이터",
        "manual": "수동 입력",
        "mlb_stats_api": "이전 외부 기록",
        "legacy_external": "이전 외부 기록",
    }
    stats["source_label"] = stats["data_source"].fillna("manual").map(
        lambda value: source_names.get(str(value), str(value))
    )
    stats["choice_label"] = stats.apply(
        lambda row: (
            f"{row['display_name']} · {row['league']} · {int(row['season_year'])}시즌 · "
            f"{row['record_type']} · {row['source_label']} · 기록 ID {int(row['stat_id'])}"
        ), axis=1,
    )
    options = stats.sort_values(["season_year", "display_name", "record_type"], ascending=[False, True, True], kind="stable")
    stat_ids = options["stat_id"].astype(int).tolist()
    selected_stat_id = st.selectbox(
        "분석할 선수와 시즌",
        stat_ids,
        format_func=lambda value: str(options.loc[options["stat_id"] == value, "choice_label"].iloc[0]),
        key="ai_report_stat_id",
    )
    selected_row = options.loc[options["stat_id"] == selected_stat_id].iloc[0]
    player_id = int(selected_row["player_id"])
    player = repo.get_player(player_id)
    role_group = valuation.infer_role_group(player, str(selected_row["record_type"]))
    currency = valuation.LEAGUE_CURRENCY.get(str(selected_row["league"]), "")
    comparables = repo.list_contract_comparables(
        league=str(selected_row["league"]), role_group=role_group
    )

    hero_sub = " · ".join(x for x in [
        str(player.get("position") or ""), str(player.get("current_team") or ""),
        f"담당 {player.get('assigned_agent')}" if player.get("assigned_agent") else "",
        f"{selected_row['league']} {int(selected_row['season_year'])}시즌 · {role_group}",
    ] if x)
    t.hero_header(
        player.get("name", "이름 미확인"), player.get("portrait_key"), hero_sub,
        badge_html=t.player_status_badge(player.get("agency_status")),
    )
    saved_count = len(repo.list_ai_player_reports(player_id=player_id, limit=50))
    t.kpi_row([
        dict(label="선택 시즌", value=f"{int(selected_row['season_year'])}시즌",
             sub=f"{selected_row['league']} · {selected_row['record_type']}",
             icon="calendar_month", tone="info"),
        dict(label="기록 구분", value=str(selected_row["source_label"]),
             sub="가상 데이터" if int(selected_row.get("is_synthetic") or 0) else "일반 등록 데이터",
             icon="database", tone="warning" if int(selected_row.get("is_synthetic") or 0) else "info"),
        dict(label="계약 비교자료", value=f"{len(comparables)}건",
             sub=f"{selected_row['league']} · {role_group}", icon="compare_arrows", tone="info"),
        dict(label="저장된 AI 보고서", value=f"{saved_count}건",
             sub="아래 이력에서 확인", icon="description", tone="success"),
    ])

    league_average_comparison = None
    try:
        cached_average_snapshot = league_averages.get_snapshot(
            str(selected_row["league"]), int(selected_row["season_year"])
        )
        if cached_average_snapshot and cached_average_snapshot.get("coverage_complete"):
            average = league_averages.calculate_position_average(
                cached_average_snapshot, str(selected_row["record_type"]), str(player.get("position") or "")
            )
            player_stat_for_average = selected_row.to_dict()
            if str(selected_row["record_type"]) == "타자":
                pa = pd.to_numeric(pd.Series([selected_row.get("plate_appearances")]), errors="coerce").iloc[0]
                so = pd.to_numeric(pd.Series([selected_row.get("strikeouts")]), errors="coerce").iloc[0]
                if pd.notna(pa) and pa > 0 and pd.notna(so):
                    player_stat_for_average["strikeout_rate"] = float(so) / float(pa) * 100
            else:
                outs = league_averages.innings_to_outs(selected_row.get("innings_pitched"))
                er = pd.to_numeric(pd.Series([selected_row.get("earned_runs")]), errors="coerce").iloc[0]
                ha = pd.to_numeric(pd.Series([selected_row.get("hits_allowed")]), errors="coerce").iloc[0]
                bb = pd.to_numeric(pd.Series([selected_row.get("pitch_walks")]), errors="coerce").iloc[0]
                so = pd.to_numeric(pd.Series([selected_row.get("pitch_strikeouts")]), errors="coerce").iloc[0]
                if outs and pd.notna(er):
                    player_stat_for_average["era"] = float(er) * 27 / outs
                if outs and pd.notna(ha) and pd.notna(bb):
                    player_stat_for_average["whip"] = (float(ha) + float(bb)) / (outs / 3)
                if outs and pd.notna(so):
                    player_stat_for_average["k_per_9"] = float(so) * 27 / outs
                if outs and pd.notna(bb):
                    player_stat_for_average["bb_per_9"] = float(bb) * 27 / outs
            league_average_comparison = league_averages.build_player_comparison(player_stat_for_average, average)
    except (league_averages.LeagueAverageError, ValueError):
        league_average_comparison = None
    if league_average_comparison:
        t.note("DB에 사전 저장된 연도별 리그 평균을 AI 보고서의 비교 근거로 포함합니다.")
    else:
        t.note("해당 시즌의 리그 평균이 DB에 없어 AI 보고서에는 평균 비교를 포함하지 않습니다. 이 기능은 외부 통계 API를 호출하지 않습니다.")

    with st.expander("추가 관리 기록 포함 (선택)", expanded=False):
        st.caption("선수와 관련된 기존 기록을 더 포함할 수 있습니다. 선택한 내용은 외부 AI 서비스로 전달됩니다.")
        available_contracts = repo.list_contracts(player_id=player_id)
        available_sponsorships = repo.list_sponsorship_deals(player_id=player_id)
        available_activities = repo.list_activities(player_id=player_id, limit=12)
        c1, c2, c3 = st.columns(3)
        c1.metric("계약", len(available_contracts))
        c2.metric("스폰서십", len(available_sponsorships))
        c3.metric("최근 활동", len(available_activities))
        include_agency_records = st.checkbox(
            "기존 관리 기록을 보고서에 포함",
            value=False,
            key="ai_report_include_agency_records",
            help="켜면 계약·스폰서십의 종류·상대·상태·기간과 최근 활동이 전달됩니다. 금액·메모·연락처는 보내지 않습니다.",
        )
        ai_report_ui.scope_badges(
            ["계약·스폰서십(종류·상대·상태·기간)", "최근 활동"] if include_agency_records else [],
            ["금액", "메모", "연락처"] + ([] if include_agency_records else ["계약·스폰서십·활동 기록"]),
        )

    if include_agency_records:
        contracts, sponsorships, activities = (
            available_contracts, available_sponsorships, available_activities
        )
    else:
        contracts, sponsorships, activities = (
            available_contracts.iloc[0:0], available_sponsorships.iloc[0:0],
            available_activities.iloc[0:0],
        )

    t.section_title("보고서 설정")
    with st.form("ai_negotiation_report_form"):
        with st.expander("AI 설정", expanded=False):
            provider = st.selectbox("AI 제공자", ["Gemini", "Groq"], key="ai_report_provider")
            configured = _configured_key(provider)
            entered_key = st.text_input(
                "API 키",
                type="password",
                placeholder="직접 입력하거나 실행 환경에 미리 설정하세요.",
                key=f"ai_report_api_key_{provider}",
            )
            st.caption("사용 가능한 모델은 자동으로 선택합니다. API 키는 데이터베이스에 저장하지 않습니다.")
            if configured:
                st.caption("실행 환경에 API 키가 설정되어 있습니다.")

        st.markdown("**계약 관련 정보 — 선택 입력**")
        p1, p2 = st.columns(2)
        target_amount = p1.number_input(
            f"희망 연간 금액 ({currency}) · 선택",
            min_value=0.0, value=0.0, step=1_000_000.0 if currency != "USD" else 100_000.0,
            format="%.0f", help="0으로 두면 입력하지 않은 것으로 처리합니다.",
        )
        minimum_amount = p2.number_input(
            f"내부 검토 최저선 ({currency}) · 선택",
            min_value=0.0, value=0.0, step=1_000_000.0 if currency != "USD" else 100_000.0,
            format="%.0f", help="외부에 공개하지 않을 내부 협상 참고값입니다. 0이면 입력하지 않은 것으로 처리합니다.",
        )
        priorities = st.multiselect(
            "보고서에서 함께 살펴볼 항목",
            ["연간 계약 금액", "보장 금액", "계약 기간", "추가 조건", "선수 역할"],
            default=["연간 계약 금액", "보장 금액"],
        )
        negotiation_notes = st.text_area(
            "추가 메모",
            placeholder="예: 계약 기간보다 보장 금액을 우선 검토. 구단이 제시한 역할과 옵션 조건 확인 필요.",
            help="입력한 메모는 AI 문서 작성에 전달되므로 외부 전송을 원하지 않는 민감정보는 입력하지 마세요.",
        )
        generate = st.form_submit_button("AI 분석 보고서 만들기", type="primary", use_container_width=True)

    if generate:
        api_key = entered_key.strip() or configured
        if not api_key:
            st.error("Gemini 또는 Groq API 키가 필요합니다.")
        elif target_amount and minimum_amount and minimum_amount > target_amount:
            st.error("내부 검토 최저선은 희망 연간 금액보다 클 수 없습니다.")
        else:
            negotiation_context = {
                "currency": currency,
                "agent_target_annual_amount": target_amount if target_amount > 0 else None,
                "internal_review_floor_annual_amount": minimum_amount if minimum_amount > 0 else None,
                "priorities": priorities,
                "agent_notes": negotiation_notes.strip() or None,
                "include_agency_records": bool(include_agency_records),
            }
            try:
                with st.spinner("근거 자료를 정리하고 AI 보고서를 작성하고 있습니다..."):
                    evidence = ai_reports.build_evidence_bundle(
                        stats,
                        player,
                        int(selected_stat_id),
                        comparables,
                        contracts=contracts,
                        sponsorships=sponsorships,
                        activities=activities,
                        negotiation_context=negotiation_context,
                        league_average_comparison=league_average_comparison,
                    )
                    generation = ai_reports.generate_negotiation_report(
                        provider, api_key, evidence
                    )
                    report_markdown = generation.text
                st.session_state["diamond_rep_ai_report_result"] = {
                    "stat_id": int(selected_stat_id),
                    "player_id": player_id,
                    "provider": provider,
                    "model": generation.model,
                    "attempted_models": list(generation.attempted_models),
                    "fallback_used": generation.fallback_used,
                    "evidence": evidence,
                    "markdown": report_markdown,
                    "negotiation_context": negotiation_context,
                }
                st.success("보고서를 작성했습니다. 아래에서 내용을 검토하고 저장할 수 있습니다.")
            except (ValueError, ai_reports.AIReportError) as exc:
                st.error(str(exc))
            except Exception as exc:
                st.error(f"보고서 작성 중 예상하지 못한 오류가 발생했습니다: {exc}")

    current = st.session_state.get("diamond_rep_ai_report_result")
    if current and current.get("stat_id") == int(selected_stat_id):
        st.divider()
        t.section_title("생성된 보고서", "근거 요약을 먼저 확인한 뒤 AI 의견 초안을 읽어보세요.")
        evidence = current["evidence"]
        profile = evidence.get("player_profile", {})
        ai_report_ui.meta_card([
            ("선수", f"{profile.get('name', '선수')} · {evidence['report_scope']['league']} · "
                     f"{evidence['report_scope']['selected_season']}시즌"),
            ("AI 제공자 / 모델", f"{current['provider']} / {current['model']}"),
            ("대체 모델 사용", "예 — " + " → ".join(current.get("attempted_models", []))
             if current.get("fallback_used") else "아니요"),
            ("보고서 성격", "AI 의견 초안 (DB 기록 사실과 구분해 확인)"),
        ])
        ai_report_ui.evidence_overview(evidence, currency)
        t.section_title("AI 의견 초안")
        ai_report_ui.report_body(current["markdown"], key="ai-report-body-generated")
        dl_col, save_col = st.columns(2)
        with dl_col:
            st.download_button(
                "보고서 다운로드 (.md)",
                data=current["markdown"],
                file_name=f"diamond_rep_negotiation_{player_id}_{selected_stat_id}.md",
                mime="text/markdown",
                type="primary",
                key="download_ai_report",
                use_container_width=True,
            )
        with save_col:
            save_clicked = st.button("보고서 저장", key="save_ai_report", use_container_width=True)
        if save_clicked:
            try:
                title = f"{profile.get('name', '선수')} · {evidence['report_scope']['selected_season']}시즌 협상 준비 보고서"
                report_id = repo.save_ai_player_report({
                    "player_id": player_id,
                    "stat_id": int(selected_stat_id),
                    "provider": current["provider"],
                    "model": current["model"],
                    "report_title": title,
                    "report_markdown": current["markdown"],
                    "evidence_json": json.dumps(evidence, ensure_ascii=False, allow_nan=False),
                    "negotiation_json": json.dumps(current["negotiation_context"], ensure_ascii=False, allow_nan=False),
                })
                st.success(f"보고서를 저장했습니다. 보고서 ID: {report_id}")
                st.rerun()
            except ValueError as exc:
                st.error(str(exc))

        with st.expander("AI에 전달한 근거 자료 확인", expanded=False):
            st.json(evidence, expanded=False)

    st.divider()
    t.section_title("이전에 만든 보고서", "저장 시점의 근거와 함께 보관된 보고서입니다.")
    history = repo.list_ai_player_reports(player_id=player_id, limit=50)
    if history.empty:
        t.render('<div class="dr-card dr-empty">이 선수에 대해 저장된 AI 보고서가 없습니다. '
                 '위에서 보고서를 만들고 저장하면 여기에 쌓입니다.</div>')
    else:
        t.table(t.records(history), [
            ("작성일시", lambda r: str(r["created_at"])[:16]),
            ("보고서", "report_title"),
            ("AI 제공자", lambda r: t.badge(r["provider"], "info")),
            ("모델", "model"),
        ])
        report_ids = history["report_id"].astype(int).tolist()
        selected_report_id = st.selectbox(
            "저장된 보고서",
            report_ids,
            format_func=lambda value: (
                f"{history.loc[history['report_id'] == value, 'created_at'].iloc[0]} · "
                f"{history.loc[history['report_id'] == value, 'provider'].iloc[0]} · "
                f"{history.loc[history['report_id'] == value, 'report_title'].iloc[0]}"
            ),
            key="selected_saved_ai_report",
        )
        saved_report = repo.get_ai_player_report(int(selected_report_id))
        if saved_report:
            ai_report_ui.meta_card([
                ("보고서", saved_report["report_title"]),
                ("선수", saved_report.get("player_name")),
                ("작성일시", str(saved_report["created_at"])[:16]),
                ("AI 제공자 / 모델", f"{saved_report['provider']} / {saved_report['model']}"),
                ("보고서 ID", str(saved_report["report_id"])),
            ])
            try:
                saved_evidence = json.loads(saved_report.get("evidence_json") or "{}")
            except (ValueError, TypeError):
                saved_evidence = {}
            if saved_evidence:
                ai_report_ui.evidence_overview(saved_evidence, currency)
            t.section_title("저장된 AI 의견 초안")
            ai_report_ui.report_body(saved_report["report_markdown"], key="ai-report-body-saved")
            st.download_button(
                "저장된 보고서 다운로드 (.md)",
                data=saved_report["report_markdown"],
                file_name=f"diamond_rep_report_{saved_report['report_id']}.md",
                mime="text/markdown",
                key="download_saved_ai_report",
            )

    st.warning(
        "외부 AI API에 선수 프로필과 선택한 시즌 성적, 협상 입력값이 전송됩니다. 에이전시 계약·스폰서십·활동 기록은 "
        "위 선택을 켠 경우에만 추가 전송됩니다. 민감하거나 외부 전송 권한이 없는 정보는 입력·등록하지 마세요. "
        "API 키는 보고서 DB에 저장하지 않습니다."
    )
    st.caption(
        "AI 작성 결과는 내부 검토 초안입니다. 실제 계약 협상 전에는 원자료, 계약 비교자료의 출처, "
        "리그별 규정과 계약 조건을 담당자가 직접 확인해야 합니다."
    )


if __name__ == "__main__":
    render()
