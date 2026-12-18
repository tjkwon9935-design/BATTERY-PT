"""v0.5.4 선수 시즌 추세 분석 화면."""
import pandas as pd
import streamlit as st

from diamond_rep import charts
from diamond_rep import repository as repo
from diamond_rep import trends
from diamond_rep import theme as t


def render() -> None:
    t.section_title("선수 시즌 추세 분석", "한 시즌의 순위가 아닌, 여러 시즌에 걸친 경기력 변화를 확인합니다.")
    st.caption("같은 리그와 데이터 출처의 기록만 비교합니다. 추세는 미래 성적을 예측하지 않습니다.")

    all_stats = repo.list_season_stats()
    if all_stats.empty:
        st.info("분석할 기록이 없습니다. 선수 프로필에 시즌 기록을 등록하거나 외부 자료를 가져오세요.")
        t.safe_page_link("views/agency_management.py", label="에이전시 관리로 이동", icon=":material/dataset:")
        return

    # 최초 제공된 8명 데모 기록과 사용자가 등록한 기록을 구분한다.
    sources = all_stats.get("data_source", pd.Series("manual", index=all_stats.index)).fillna("manual").astype(str)
    codes = all_stats.get("synthetic_code", pd.Series("", index=all_stats.index)).fillna("").astype(str)
    demo_mask = codes.str.startswith("SEED-DEMO-") | sources.eq("demo_seed_v052")
    cohorts = {}
    if demo_mask.any():
        cohorts["기본 데모 기록"] = all_stats.loc[demo_mask].copy()
    if (~demo_mask).any():
        cohorts["등록된 선수 기록"] = all_stats.loc[~demo_mask].copy()

    cohort_names = list(cohorts)
    selected_cohort = st.selectbox("기록 구분", cohort_names, key="trend_cohort")
    st.caption(f"분석 범위: {selected_cohort}")
    frame = cohorts[selected_cohort]

    players = (frame[["player_id", "player_name"]].drop_duplicates()
               .sort_values("player_name", kind="stable"))
    player_options = {int(row.player_id): str(row.player_name) for row in players.itertuples()}
    selected_player_id = st.selectbox(
        "선수 선택", list(player_options), format_func=lambda value: player_options[value], key="trend_player"
    )
    player_rows = frame.loc[pd.to_numeric(frame["player_id"], errors="coerce") == selected_player_id]
    record_types = [kind for kind in ("타자", "투수") if kind in player_rows["record_type"].unique()]
    if not record_types:
        st.info("선택한 선수에게 분석 가능한 시즌 기록이 없습니다.")
        return
    record_type = st.selectbox("기록 유형", record_types, key="trend_record_type")

    with st.expander("최소 표본 기준", expanded=False):
        c1, c2 = st.columns(2)
        min_pa = c1.number_input("타자 최소 타석(PA)", min_value=0, max_value=700, value=100, step=25)
        min_ip = c2.number_input("투수 최소 이닝(IP)", min_value=0, max_value=250, value=30, step=10)

    try:
        report = trends.build_season_trend_report(
            frame, selected_player_id, record_type, min_pa=int(min_pa), min_ip=float(min_ip)
        )
    except ValueError as exc:
        st.warning(str(exc))
        return

    st.divider()
    left, right = st.columns([1, 2])
    with left:
        st.metric("종합 추세", report["summary"])
    with right:
        st.write(report["summary_detail"])

    season_rows = report["season_rows"].copy()
    if season_rows.empty:
        st.info("표시할 시즌 기록이 없습니다.")
    else:
        metric_map = trends.BATTER_METRICS if record_type == "타자" else trends.PITCHER_METRICS
        metric_label = st.selectbox("추이 그래프 지표", list(metric_map), key="trend_metric")
        metric_key, direction, _threshold = metric_map[metric_label]
        chart_rows = season_rows.loc[season_rows[metric_key].notna(), ["season_year", metric_key]].copy()
        if chart_rows.empty:
            st.info("선택한 지표의 기록이 없습니다.")
        else:
            chart_rows = chart_rows.sort_values("season_year")
            points = [
                (f"{int(row.season_year)}시즌", float(getattr(row, metric_key)))
                for row in chart_rows.itertuples()
            ]
            t.render_trend_chart(
                points, metric_label,
                decimals=charts.metric_decimals(metric_key),
                higher_is_better=(direction == "higher"),
            )

        display_columns = ["season_year", "team", "sample_display"] + [value[0] for value in metric_map.values()]
        display = season_rows[[col for col in display_columns if col in season_rows.columns]].copy()
        labels = {"season_year": "시즌", "team": "구단", "sample_display": "표본"}
        labels.update({value[0]: label for label, value in metric_map.items()})
        t.df_table(display.rename(columns=labels))
        st.caption("표본이 기준에 미달한 시즌은 추세 판정에서 제외하지만 기록 자체는 표에 표시합니다.")

    if not report["changes"].empty:
        t.section_title("최근 비교 시즌 변화")
        changed = report["changes"][[
            "metric", "previous_year", "current_year", "previous_display", "current_display", "change_display", "direction"
        ]].rename(columns={
            "metric": "지표", "previous_year": "이전 시즌", "current_year": "최근 시즌",
            "previous_display": "이전 기록", "current_display": "최근 기록", "change_display": "변화량", "direction": "변화 판정",
        })
        t.df_table(changed)
    else:
        st.info("유효한 표본을 충족하는 시즌이 2개 이상이어야 시즌 간 변화량을 계산할 수 있습니다.")

    with st.expander("분석 기준 및 해석 주의", expanded=False):
        for note in report["notes"]:
            st.markdown(f"- {note}")


if __name__ == "__main__":
    render()
