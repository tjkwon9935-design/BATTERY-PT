"""선수 성적과 비교 계약 자료를 활용한 예상 계약 가치."""
from __future__ import annotations

import hashlib
import json
from datetime import date

import pandas as pd
import streamlit as st

from diamond_rep import charts
from diamond_rep import repository as repo
from diamond_rep import theme as t
from diamond_rep import valuation
from diamond_rep import valuation_sources
from diamond_rep import analysis_roster


def _valuation_snapshot_key(report: dict) -> str:
    snapshot = {
        "comparables": report["comparables"].to_json(orient="records", force_ascii=False, date_format="iso"),
        "player_id": report["player_id"],
        "stat_id": report["stat_id"],
        "evidence_mode": report["evidence_mode"],
        "amount_basis": report.get("amount_basis"),
        "estimate": [report["estimate_low"], report["estimate_base"], report["estimate_high"]],
        "performance_percentile": report.get("performance_percentile"),
        "multiplier": report.get("multiplier"),
        "target_metrics": report.get("target_metrics"),
    }
    snapshot_json = json.dumps(snapshot, ensure_ascii=False, sort_keys=True, default=str)
    digest = hashlib.sha256(snapshot_json.encode("utf-8")).hexdigest()[:12]
    return f"diamond_rep_valuation_snapshot_{report['stat_id']}_{report['evidence_mode']}_{digest}"


def _save_valuation_once(report: dict) -> int:
    key = _valuation_snapshot_key(report)
    existing = st.session_state.get(key)
    if existing:
        return int(existing)
    valuation_id = repo.save_player_valuation(valuation.valuation_to_repository_payload(report))
    st.session_state[key] = int(valuation_id)
    return int(valuation_id)


def _show_valuation_report(report: dict) -> None:
    st.divider()
    t.section_title(f"{report['player_name']} · {report['season_year']}시즌 평가")
    st.caption(
        f"비교 자료 {report['comparable_count']}건 · "
        f"{report['evidence_label']}"
    )
    with st.expander("평가 자료와 계산 기준 자세히 보기"):
        st.write(f"자료 구분: {report['evidence_mode']}")
        st.write(f"금액 기준: {report.get('amount_basis', '연간 기본 연봉')}")
        st.write(f"자료 충분도: {report['confidence_label']}")
        if report.get("performance_percentile") is not None:
            st.write(f"비교 선수 중 위치: {report['performance_percentile']:.0f}%")
            st.write(f"계산 조정값: {report['multiplier']:.3f}배")
    if report["evidence_mode"] == "가상 시연 자료":
        st.warning("가상 계약자료만 사용한 시연 결과입니다. 실제 선수의 연봉이나 구단 협상 근거로 사용하면 안 됩니다.")
    m1, m2, m3 = st.columns(3)
    m1.metric("낮은 범위", valuation.format_money(report["estimate_low"], report["currency"]))
    m2.metric("기준 금액", valuation.format_money(report["estimate_base"], report["currency"]))
    m3.metric("높은 범위", valuation.format_money(report["estimate_high"], report["currency"]))
    t.render(charts.value_range_bar(
        report["estimate_low"], report["estimate_base"], report["estimate_high"],
        lambda amount: valuation.format_money(amount, report["currency"]),
    ))
    st.caption(
        f"동일 리그·역할의 비교 계약 {report['comparable_count']}건 · "
        + (f"비교 선수 기준 경기력 위치 {report['performance_percentile']:.0f}% · "
           f"계산 조정계수 {report['multiplier']:.3f}배"
           if report["performance_percentile"] is not None else "경기력 비교 자료 부족 · 조정계수 1.000배")
    )

    columns = [
        "comparable_label", "player_name", "team_name", "season_year", "contract_years",
        "annual_value", "currency", "amount_basis", "data_status", "source_type", "source_name",
    ]
    comp_display = report["comparables"][[c for c in columns if c in report["comparables"].columns]].copy().rename(columns={
        "comparable_label": "비교 자료", "player_name": "선수", "team_name": "구단",
        "season_year": "기준 시즌", "contract_years": "기간/자료 단위(년)", "annual_value": "연간 금액",
        "currency": "통화", "amount_basis": "금액 종류", "data_status": "자료 상태",
        "source_type": "자료 방식", "source_name": "출처",
    })
    t.section_title("계산에 참고한 계약 자료")
    t.df_table(comp_display)
    with st.expander("계산 방법과 주의사항", expanded=False):
        st.markdown(report["method_notes"])

    save_col, _ = st.columns([1, 3])
    if save_col.button("이 평가 결과 저장", key="save_valuation_snapshot"):
        try:
            valuation_id = _save_valuation_once(report)
            st.success(f"평가 스냅샷을 저장했습니다. (평가 ID: {valuation_id})")
        except ValueError as exc:
            st.warning(str(exc))


def render() -> None:
    t.section_title(
        "예상 계약 가치",
        "선수 기록과 비슷한 계약 자료를 바탕으로 연간 금액의 참고 범위를 계산합니다.",
    )
    st.info(
        "선수 성적과 비교 계약 자료를 바탕으로 예상 금액을 계산합니다. "
        "실제 자료와 가상 자료는 섞지 않으며, 계산 근거와 비교 자료를 확인할 수 있습니다."
    )
    st.caption("분석 대상은 에이전시 기본 관리 선수 8명으로 제한됩니다. 리그·계약 근거가 부족하면 금액 산출을 보류합니다.")

    valuation_tab, comps_tab = st.tabs(["예상 금액", "비교 자료 및 CSV 가져오기"])

    with valuation_tab:
        all_stats = repo.list_season_stats()
        if all_stats.empty:
            st.info("선수 시즌 기록을 먼저 등록해 주세요.")
            t.safe_page_link("views/agency_management.py", label="에이전시 관리로 이동", icon=":material/dataset:")
        else:
            players_frame = analysis_roster.filter_analysis_players(repo.list_players())
            if players_frame.empty:
                st.info("선수 분석 대상인 기본 관리 선수 8명을 찾을 수 없습니다.")
                return
            stats = all_stats.merge(players_frame[["player_id", "name"]], on="player_id", how="inner")
            stats["choice_label"] = stats.apply(
                lambda row: f"{row['name']} · {row['league']} · {int(row['season_year'])}시즌 · {row['record_type']} · {row.get('team') or '구단 미입력'}",
                axis=1,
            )
            options = stats.sort_values(["season_year", "name"], ascending=[False, True], kind="stable")
            stat_ids = options["stat_id"].astype(int).tolist()
            selected_stat_id = st.selectbox(
                "평가할 선수·시즌", stat_ids,
                format_func=lambda value: str(options.loc[options["stat_id"] == value, "choice_label"].iloc[0]),
                key="valuation_stat_id",
            )
            selected_row = options.loc[options["stat_id"] == selected_stat_id].iloc[0]
            selected_player = repo.get_player(int(selected_row["player_id"]))
            role_group = valuation.infer_role_group(selected_player, str(selected_row["record_type"]))
            comps = repo.list_contract_comparables(league=str(selected_row["league"]), role_group=role_group)
            currency = valuation.LEAGUE_CURRENCY.get(str(selected_row["league"]), "")
            st.caption(
                f"분석 기준: {selected_row['league']} · {role_group} · "
                f"{int(selected_row['season_year'])}시즌 · {currency}"
            )
            st.caption("표시 금액은 1년 기준 참고 범위입니다. 여러 해 계약의 총액이나 보장 금액과는 다릅니다.")
            valuation_supported = bool(currency)
            if not valuation_supported:
                st.warning(
                    f"{selected_row['league']} 리그의 계약 비교자료 또는 통화 기준이 부족하여 예상 금액을 계산할 수 없습니다. "
                    "추가 비교자료가 등록되면 계산할 수 있습니다."
                )
            player_reference = repo.get_player_demo_comparable(int(selected_player["player_id"]))
            if player_reference:
                with st.container(border=True):
                    t.section_title("이 선수와 1:1로 연결된 계약 비교자료")
                    st.warning(
                        "아래 자료는 선수의 등록 시즌 성적을 입력값으로 생성한 가상 시연 자료입니다. "
                        "실제 선수 연봉이나 실제 구단 계약 사례가 아닙니다."
                    )
                    r1, r2, r3 = st.columns(3)
                    r1.metric("연간 가상 비교 금액", valuation.format_money(
                        float(player_reference["annual_value"]), str(player_reference["currency"])
                    ))
                    r2.metric("연결 시즌", f"{player_reference.get('reference_season_year') or player_reference['season_year']}시즌")
                    r3.metric("연결 자료", "1:1 매칭")
                    st.caption(
                        f"대상 선수: {player_reference.get('reference_player_name') or selected_player['name']} · "
                        f"역할: {player_reference['role_group']} · "
                        f"등록 구단: {player_reference.get('reference_team') or player_reference.get('team_name') or '-'} · "
                        f"자료 상태: {player_reference['data_status']}"
                    )
                    st.caption(player_reference.get("notes") or "시연용 가상 비교자료입니다.")
            is_synthetic_player = bool(int(selected_player.get("is_synthetic") or 0))
            if is_synthetic_player:
                st.warning(
                    "선택한 선수는 가상 데이터입니다. 실제 계약자료와 함께 평가하면 실제 시장 자료처럼 오해할 수 있어 "
                    "가상 시연 자료만 선택할 수 있습니다. 실제 가치평가에는 실제 선수 성적 자료가 필요합니다."
                )
                evidence_options = ["가상 시연 자료"]
            else:
                evidence_options = ["자동", "출처 확인 자료", "가상 시연 자료"]
            evidence_mode = st.radio(
                "참고할 계약 자료",
                evidence_options,
                horizontal=True,
                help="확인된 실제 자료가 있으면 우선 사용합니다. 실제 자료와 가상 자료는 함께 계산하지 않습니다.",
                key=f"valuation_evidence_mode_{int(selected_player['player_id'])}",
            )
            scoped_comps = comps.loc[
                (comps["league"].astype(str) == str(selected_row["league"]))
                & (comps["role_group"].astype(str) == role_group)
                & (pd.to_numeric(comps["season_year"], errors="coerce") <= int(selected_row["season_year"]))
                & (pd.to_numeric(comps["season_year"], errors="coerce") >= int(selected_row["season_year"]) - 2)
            ].copy()
            if evidence_mode == "출처 확인 자료":
                mode_status = ["출처 확인"]
            elif evidence_mode == "가상 시연 자료":
                mode_status = ["시뮬레이션"]
            else:
                mode_status = ["출처 확인"] if not scoped_comps.loc[scoped_comps["data_status"] == "출처 확인"].empty else ["시뮬레이션"]
            basis_pool = scoped_comps.loc[scoped_comps["data_status"].isin(mode_status)].copy()
            available_bases = sorted(
                set(basis_pool.get("amount_basis", pd.Series(dtype=str)).fillna("연간 기본 연봉").astype(str)),
                key=lambda value: (
                    {"연간 기본 연봉": 0, "연평균 계약금액": 1, "보도 추정 연봉": 2}.get(value, 99), value
                ),
            )
            basis_options = ["자동 선택"] + available_bases
            selected_basis_label = st.selectbox(
                "금액 종류", basis_options,
                help="기본 연봉, 계약 평균 금액, 보도 추정 금액은 서로 구분해 계산합니다.",
                key=f"valuation_amount_basis_{int(selected_player['player_id'])}_{int(selected_stat_id)}_{evidence_mode}",
            )
            amount_basis = "자동" if selected_basis_label.startswith("자동") else selected_basis_label

            if st.button("예상 금액 확인", type="primary", key="calculate_valuation", disabled=not valuation_supported):
                try:
                    report = valuation.estimate_player_value(
                        stats, selected_player, int(selected_stat_id), comps,
                        evidence_mode=evidence_mode, amount_basis=amount_basis,
                    )
                    st.session_state["diamond_rep_current_valuation"] = report
                    st.session_state["diamond_rep_current_valuation_stat_id"] = int(selected_stat_id)
                except ValueError as exc:
                    st.warning(str(exc))

            report = st.session_state.get("diamond_rep_current_valuation")
            report_stat_id = st.session_state.get("diamond_rep_current_valuation_stat_id")
            if (report and report_stat_id == int(selected_stat_id)
                    and report.get("requested_evidence_mode") == evidence_mode
                    and report.get("requested_amount_basis", "자동") == amount_basis):
                _show_valuation_report(report)

            saved = repo.list_player_valuations()
            if not saved.empty:
                st.divider()
                t.section_title("저장된 평가 이력")
                display = saved[[
                    "created_at", "player_name", "league", "season_year", "role_group", "estimate_low",
                    "estimate_base", "estimate_high", "currency", "confidence_label", "evidence_label",
                ]].copy().rename(columns={
                    "created_at": "저장 일시", "player_name": "선수", "league": "리그", "season_year": "시즌",
                    "role_group": "역할", "estimate_low": "하한", "estimate_base": "기준", "estimate_high": "상한",
                    "currency": "통화", "confidence_label": "참고 등급", "evidence_label": "자료 구분",
                })
                t.df_table(display)

    with comps_tab:
        t.section_title("비교자료 관리")
        st.caption(
            "연간 기본 연봉과 연평균 계약금액을 구분해 기록하세요. 계약 총액을 연간 금액 칸에 그대로 입력하면 안 됩니다. "
            "초기 데모에서는 체결된 에이전시 위임 계약 선수마다 해당 선수의 시즌 기록에 연결된 1:1 가상 비교자료를 제공합니다."
        )
        current_comps = repo.list_contract_comparables()
        if st.button("예시 계약자료 추가", key="seed_demo_comparables"):
            try:
                count = valuation.seed_demo_comparables()
                st.success(f"가상 비교자료 {count}건을 등록했습니다. 기존 자료는 중복 등록하지 않았습니다.")
                st.rerun()
            except Exception as exc:
                st.error(f"데모 자료 등록 중 오류가 발생했습니다: {exc}")

        with st.expander("새 계약 비교자료 직접 등록", expanded=current_comps.empty):
            with st.form("add_comparable_form"):
                c1, c2 = st.columns(2)
                label = c1.text_input("비교 자료 이름", placeholder="예: 2026시즌 외야수 연봉")
                league = c2.selectbox("리그", ["KBO", "NPB", "MLB", "아마추어", "독립리그"], key="new_comp_league")
                c3, c4, c5 = st.columns(3)
                role = c3.selectbox("선수 역할", valuation.ROLE_GROUPS, key="new_comp_role")
                season = c4.number_input("기준 시즌", min_value=1900, max_value=2100, value=date.today().year, step=1)
                years = c5.number_input("계약 기간(년)", min_value=1, max_value=15, value=1, step=1)
                c6, c7 = st.columns(2)
                annual = c6.number_input("연간 금액", min_value=1.0, value=100_000_000.0, step=10_000_000.0, format="%.0f")
                basis = c7.selectbox("금액 종류", ["연간 기본 연봉", "연평균 계약금액", "보도 추정 연봉"])
                player_name = st.text_input("선수 이름 (선택)")
                team_name = st.text_input("구단 이름 (선택)")
                status = st.selectbox("자료 상태", ["출처 확인", "확인 필요", "시뮬레이션"], key="new_comp_status")
                source_type = st.selectbox("자료 방식", ["공식 발표", "언론 보도", "수동 등록", "CSV 가져오기"])
                source_name = st.text_input("출처명", placeholder="공식 발표 기관 또는 언론사")
                source_url = st.text_input("출처 URL", placeholder="https://...")
                notes = st.text_area("메모", placeholder="금액에 계약금·인센티브가 포함되는지 등")
                add = st.form_submit_button("비교자료 등록")
                if add:
                    try:
                        repo.add_contract_comparable({
                            "comparable_label": label, "league": league, "season_year": int(season),
                            "role_group": role, "contract_type": "선수-구단 계약", "contract_years": int(years),
                            "annual_value": float(annual), "currency": valuation.LEAGUE_CURRENCY[league],
                            "data_status": status, "source_name": source_name, "source_url": source_url,
                            "player_name": player_name, "team_name": team_name, "source_type": source_type,
                            "amount_basis": basis, "notes": notes,
                        })
                        st.success("계약 비교자료를 등록했습니다.")
                        st.rerun()
                    except ValueError as exc:
                        st.warning(str(exc))

        current_comps = repo.list_contract_comparables()
        if not current_comps.empty:
            f1, f2 = st.columns(2)
            filter_league = f1.selectbox("리그 필터", ["전체", "KBO", "NPB", "MLB", "아마추어", "독립리그"], key="comps_filter_league")
            filter_status = f2.selectbox("자료 상태 필터", ["전체", "시뮬레이션", "출처 확인", "확인 필요"], key="comps_filter_status")
            visible = current_comps.copy()
            if filter_league != "전체":
                visible = visible.loc[visible["league"] == filter_league]
            if filter_status != "전체":
                visible = visible.loc[visible["data_status"] == filter_status]
            display_columns = [
                "comparable_id", "comparable_label", "reference_player_name", "player_name", "team_name",
                "league", "season_year", "role_group", "contract_years", "annual_value", "currency",
                "amount_basis", "data_status", "source_type", "source_name",
            ]
            table = visible[[c for c in display_columns if c in visible.columns]].copy().rename(columns={
                "comparable_id": "ID", "comparable_label": "자료명", "reference_player_name": "1:1 연결 선수",
                "player_name": "비교자료 선수", "team_name": "구단",
                "league": "리그", "season_year": "시즌", "role_group": "역할", "contract_years": "기간(년)",
                "annual_value": "연간 금액", "currency": "통화", "amount_basis": "금액 종류",
                "data_status": "자료 상태", "source_type": "자료 방식", "source_name": "출처",
            })
            t.df_table(table)

        st.info("실제 자료는 출처명과 URL이 있어야 평가에 사용할 수 있습니다. 출처가 확인되지 않은 금액은 '확인 필요'로 저장하세요.")


        t.section_title("계약 비교자료 CSV 가져오기")
        st.write("출처가 확인된 계약 자료를 직접 등록하거나 CSV로 가져올 수 있습니다.")
        template = valuation_sources.csv_template_bytes()
        st.download_button(
            "계약자료 CSV 양식 다운로드", data=template,
            file_name="diamond_rep_contract_comparables_template.csv", mime="text/csv",
        )
        uploaded = st.file_uploader("작성한 계약자료 CSV", type=["csv"], key="contract_comparables_csv")
        if uploaded is not None and st.button("CSV 검증 후 등록", key="import_comparables_csv"):
            try:
                rows, errors = valuation_sources.import_comparables_csv(uploaded.getvalue())
                inserted = 0
                for row in rows:
                    repo.add_contract_comparable(row)
                    inserted += 1
                if inserted:
                    st.success(f"{inserted}건의 계약 비교자료를 등록했습니다.")
                if errors:
                    st.warning("일부 행은 등록하지 않았습니다. 아래 오류를 확인해 주세요.")
                    for error in errors:
                        st.write("- " + error)
                if inserted:
                    st.rerun()
            except valuation_sources.ValuationSourceError as exc:
                st.error(str(exc))
            except ValueError as exc:
                st.warning(str(exc))

        st.info("계약 비교자료는 출처와 금액 기준을 확인한 뒤 등록하세요. 출처가 불명확한 자료는 가치평가에 사용하지 않습니다.")


if __name__ == "__main__":
    render()
