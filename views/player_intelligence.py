"""규칙 기반 선수 강점·약점 분석 화면 (v0.5.1)."""
import pandas as pd
import streamlit as st

from diamond_rep import intelligence as intel
from diamond_rep import repository as repo
from diamond_rep import theme as t
from diamond_rep import analysis_roster


def render() -> None:
    t.section_title(
        "선수 강점·약점 분석",
        "같은 리그와 시즌의 선수 기록을 비교해 잘하는 부분과 더 살펴볼 부분을 확인합니다.",
    )
    st.info(
        "등록된 선수 기록을 바탕으로 비교합니다. AI가 임의로 평가를 만들지는 않습니다. "
        "비교 선수나 시즌 기록이 부족하면 판단을 보류합니다."
    )

    players = analysis_roster.filter_analysis_players(repo.list_players())
    all_stats = analysis_roster.filter_analysis_stats(repo.list_season_stats(), players)
    if all_stats.empty:
        st.warning("분석할 시즌 기록이 없습니다. 선수 관리에서 시즌 기록을 등록하거나 외부 자료를 가져오세요.")
        t.safe_page_link("views/agency_management.py", label="에이전시 관리로 이동", icon=":material/groups:")
        return

    # 초기 데모 선수의 예시 기록과 사용자가 등록한 기록을 구분한다.
    data_sources = all_stats.get("data_source", pd.Series("manual", index=all_stats.index)).fillna("manual").astype(str)
    codes = all_stats.get("synthetic_code", pd.Series("", index=all_stats.index)).fillna("").astype(str)
    demo_mask = codes.str.startswith("SEED-DEMO-") | data_sources.eq("demo_seed_v052")
    cohorts: dict[str, pd.DataFrame] = {}
    if demo_mask.any():
        cohorts["기본 데모 기록"] = all_stats.loc[demo_mask].copy()
    if (~demo_mask).any():
        cohorts["등록된 선수 기록"] = all_stats.loc[~demo_mask].copy()
    cohort_labels = list(cohorts)
    selected_cohort = st.selectbox("기록 구분", cohort_labels, key="intelligence_cohort")
    all_stats = cohorts[selected_cohort]
    st.caption(f"현재 분석 범위: {selected_cohort}")

    record_type = st.radio("분석 유형", ["타자", "투수"], horizontal=True, key="intelligence_record_type")
    available = all_stats.loc[all_stats["record_type"] == record_type].copy()
    if available.empty:
        st.info(f"등록된 {record_type} 시즌 기록이 없습니다.")
        return

    seasons = sorted(pd.to_numeric(available["season_year"], errors="coerce").dropna().astype(int).unique(), reverse=True)
    leagues = sorted(x for x in available["league"].dropna().astype(str).unique() if x)
    if not seasons or not leagues:
        st.info("시즌 또는 리그 정보가 있는 기록이 필요합니다.")
        return

    c1, c2 = st.columns(2)
    selected_season = c1.selectbox("시즌", seasons, key="intelligence_season")
    season_frame = available.loc[pd.to_numeric(available["season_year"], errors="coerce") == int(selected_season)]
    season_leagues = sorted(x for x in season_frame["league"].dropna().astype(str).unique() if x)
    selected_league = c2.selectbox("리그", season_leagues, key="intelligence_league")

    candidate_frame = season_frame.loc[season_frame["league"].astype(str) == selected_league].copy()
    player_options = {}
    for row in candidate_frame.sort_values(["player_name", "team"], kind="stable").itertuples():
        origin = getattr(row, "data_source", "manual")
        source = {
            "legacy_external": "이전 버전 외부 기록",
            "mlb_stats_api": "이전 버전 외부 기록",
            "demo_seed_v052": "기본 데모",
            "demo_seed_v086": "v0.8.6 데모",
            "manual": "수동 입력",
        }.get(origin, "기타")
        team = getattr(row, "team", "") or "구단 미입력"
        label = f"{row.player_name} · {team} · {source} · 기록 ID {row.stat_id}"
        player_options[int(row.stat_id)] = label

    if not player_options:
        st.info("선택한 시즌과 리그에 분석할 기록이 없습니다.")
        return

    selected_stat_id = st.selectbox(
        "분석할 선수 기록",
        list(player_options),
        format_func=lambda value: player_options[value],
        key="intelligence_stat_id",
    )

    with st.expander("비교 기준 설정", expanded=False):
        p1, p2 = st.columns(2)
        peer_choice = p1.selectbox(
            "필요한 비교 선수 수",
            ["1명 (탐색용)", "3명 (기본)", "5명 (엄격)"],
            index=1,
            key="intelligence_min_peers",
        )
        min_peers = int(peer_choice.split("명")[0])
        if record_type == "타자":
            min_sample = p2.selectbox("최소 타석", [50, 100, 200, 300], index=1, key="intelligence_min_pa")
            min_pa, min_ip = int(min_sample), intel.MIN_IP_DEFAULT
        else:
            min_sample = p2.selectbox("최소 투구 이닝", [10, 20, 30, 50, 100], index=2, key="intelligence_min_ip")
            min_pa, min_ip = intel.MIN_PA_DEFAULT, float(min_sample)

    try:
        report = intel.analyze_player_performance(
            all_stats,
            selected_stat_id,
            min_peers=min_peers,
            min_pa=min_pa,
            min_ip=min_ip,
        )
    except ValueError as exc:
        st.error(str(exc))
        return

    st.divider()
    name_col, source_col = st.columns([3, 1])
    with name_col:
        t.section_title(report["player_name"])
        st.caption(f"{report['season_year']}시즌 · {report['league']} · {report['team'] or '구단 미입력'} · {report['record_type']}")
    with source_col:
        st.metric("데이터 출처", report["source_label"])

    m1, m2, m3 = st.columns(3)
    m1.metric(report["sample_label"], report["sample_size_display"])
    m2.metric("비교 선수", f"{report['peer_count']}명")
    m3.metric("최소 비교 기준", f"{report['min_peers']}명")

    if not report["sample_ok"]:
        st.warning("선택 선수의 시즌 기록이 기준보다 적습니다. 강점·보완점 판단은 보류됩니다.")
    if report["peer_count"] < report["min_peers"]:
        st.warning(
            f"비교 선수가 {report['peer_count']}명으로 부족합니다. 현재는 수치만 확인할 수 있고, 강점·보완점 판단은 보류됩니다. "
            "같은 리그·시즌의 선수 기록을 더 등록해 보세요."
        )

    metrics_table = pd.DataFrame([
        {
            "지표": item["label"],
            "선수 기록": item["value_display"],
            "비교 선수 중간값": item["peer_median_display"],
            "비교 위치": item["percentile_display"],
            "결과": item["classification_display"],
            "비교 인원": item["peer_count"],
        }
        for item in report["metrics"]
    ])
    t.section_title("지표별 비교")
    t.df_table(metrics_table)
    st.caption("비교 위치는 같은 조건의 선수들과 비교했을 때 어느 정도에 있는지 %로 보여주는 값입니다.")

    left, right = st.columns(2)
    with left:
        t.section_title("강점")
        if report["strengths"]:
            for item in report["strengths"]:
                st.success(
                    f"**{item['label']} · {item['value_display']}**\n\n"
                    f"{item['interpretation']}\n\n"
                    f"분석 지표: {item['explanation']}"
                )
        else:
            st.caption("현재 기록에서 뚜렷한 강점이 확인되지 않았습니다.")
    with right:
        t.section_title("더 살펴볼 부분")
        if report["areas_to_review"]:
            for item in report["areas_to_review"]:
                st.warning(
                    f"**{item['label']} · {item['value_display']}**\n\n"
                    f"{item['interpretation']}\n\n"
                    f"분석 지표: {item['explanation']}"
                )
        else:
            st.caption("현재 기록에서 더 살펴볼 부분이 확인되지 않았습니다.")

    with st.expander("분석 기준과 유의사항", expanded=True):
        st.markdown(
            "- 선택한 리그·시즌·기록 종류가 같은 선수끼리 비교합니다. 다른 리그 기록은 섞지 않습니다.\n"
            "- 비교 선수 중 기록이 좋은 편이면 강점, 기록을 더 살펴볼 필요가 있으면 확인 항목으로 표시합니다.\n"
            "- 타자는 타석 수, 투수는 투구 이닝이 일정 기준 이상이어야 판단할 수 있습니다.\n"
            "- 한 선수가 한 시즌에 여러 구단에서 뛴 경우, 기록을 임의로 합치지 않고 가장 많은 기록이 있는 한 행을 비교에 사용합니다.\n"
            "- 이 결과는 BATTERY에 등록된 선수들과 비교한 내용입니다. 리그 전체 평균이나 외부 전문가의 정식 평가, 선수의 시장 가치를 뜻하지 않습니다."
        )
        for note in report["notes"]:
            st.caption(f"• {note}")

    report_markdown = intel.report_to_markdown(report)
    st.download_button(
        "분석 보고서 다운로드 (.md)",
        data=report_markdown,
        file_name=f"diamond_rep_{report['player_name']}_{report['season_year']}_analysis.md",
        mime="text/markdown",
        type="primary",
    )
    st.caption("v0.5.1은 Pandas 기반 규칙 분석입니다. AI가 자연어 보고서를 작성하는 기능은 v0.6 이후 개발 예정입니다.")


if __name__ == "__main__":
    render()
