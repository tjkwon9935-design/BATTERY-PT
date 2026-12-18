"""Pandas 기반 선수 성적 분석 화면."""
import pandas as pd
import streamlit as st

from diamond_rep import analytics as analysis
from diamond_rep import charts
from diamond_rep import repository as repo
from diamond_rep import theme as t


def render() -> None:
    t.section_title("리그 성적 순위", "같은 리그·시즌의 타자와 투수 기록을 비교합니다.")
    st.caption("등록된 선수 기록을 리그와 시즌별로 정리해 확인합니다.")
    all_stats = repo.list_season_stats()

    if all_stats.empty:
        st.info("분석할 시즌 기록이 없습니다. 선수 관리에서 시즌 기록을 등록하거나 외부 자료를 가져오세요.")
        t.safe_page_link("views/agency_management.py", label="에이전시 관리로 이동", icon=":material/groups:")
        return

    # 기본 데모 선수와 실제로 등록한 선수의 기록을 구분한다.
    source_values = all_stats.get("data_source", pd.Series("manual", index=all_stats.index)).fillna("manual").astype(str)
    codes = all_stats.get("synthetic_code", pd.Series("", index=all_stats.index)).fillna("").astype(str)
    demo_mask = codes.str.startswith("SEED-DEMO-") | source_values.eq("demo_seed_v052")
    cohorts: dict[str, pd.DataFrame] = {}
    if demo_mask.any():
        cohorts["기본 데모 기록"] = all_stats.loc[demo_mask].copy()
    registered_mask = ~demo_mask
    if registered_mask.any():
        cohorts["등록된 선수 기록"] = all_stats.loc[registered_mask].copy()

    cohort_labels = list(cohorts)
    selected_cohort = st.selectbox("기록 구분", cohort_labels, index=0, key="analytics_cohort")
    all_stats = cohorts[selected_cohort]
    st.caption(f"현재 표시 범위: {selected_cohort}")

    def _options_for(record_type: str) -> tuple[list[str], list[int]]:
        subset = all_stats.loc[all_stats["record_type"] == record_type]
        available_leagues = sorted(x for x in subset["league"].dropna().astype(str).unique() if x)
        available_seasons = sorted(
            pd.to_numeric(subset["season_year"], errors="coerce").dropna().astype(int).unique().tolist(),
            reverse=True,
        )
        return available_leagues, available_seasons

    batting_leagues, batting_seasons = _options_for("타자")
    pitching_leagues, pitching_seasons = _options_for("투수")

    batting_tab, pitching_tab = st.tabs(["타자 순위", "투수 순위"])

    with batting_tab:
        if not (all_stats["record_type"] == "타자").any():
            st.info("등록된 타자 시즌 기록이 없습니다.")
        else:
            f1, f2, f3 = st.columns(3)
            selected_season = f1.selectbox("시즌", batting_seasons, key="batting_season")
            selected_league = f2.selectbox("리그", batting_leagues, key="batting_league")
            min_pa = f3.selectbox("최소 타석", [0, 100, 200, 300, 400], index=0, key="batting_min_pa")
            metric_label = st.selectbox("순위 기준", list(analysis.BATTING_METRICS), key="batting_rank_metric")
            metric_field = analysis.BATTING_METRICS[metric_label]
            ranked = analysis.prepare_batting_leaderboard(
                all_stats, metric=metric_field, min_plate_appearances=min_pa,
                league=selected_league, season_year=selected_season,
            )
            if ranked.empty:
                st.info("선택한 조건을 충족하는 타자 기록이 없습니다. 최소 타석 또는 필터를 조정해 보세요.")
            else:
                st.caption("동일 리그·시즌에 등록된 선수 시즌 기록 기준입니다. 타석 기준을 높이면 표본이 적은 기록을 제외할 수 있습니다.")
                chart = ranked.head(10).copy()
                chart_value = pd.to_numeric(chart[metric_field], errors="coerce")
                decimals = charts.metric_decimals(metric_field) if metric_field in {
                    "avg", "obp", "slg", "ops"} else 0
                items = [
                    dict(
                        label=f"{int(row['rank'])}위 {row['player_name']} · {row['team'] or '-'}",
                        value=float(value),
                        value_text=charts.fmt_value(float(value), decimals),
                    )
                    for (_, row), value in zip(chart.iterrows(), chart_value)
                    if pd.notna(value)
                ]
                t.render(charts.rank_bars(
                    items,
                    note=f"{metric_label} 순위입니다. 막대 길이는 0부터 가장 큰 값까지의 비율이며, "
                         "정확한 기록은 막대 오른쪽 숫자와 아래 표를 확인하세요.",
                ))
                labels = {
                    "rank": "순위", "player_name": "선수", "season_year": "시즌", "league": "리그",
                    "team": "구단", "games": "G", "plate_appearances": "PA", "avg": "AVG",
                    "obp": "OBP", "slg": "SLG", "ops": "OPS", "home_runs": "HR", "rbi": "RBI",
                }
                t.df_table(ranked.rename(columns=labels))
                st.caption("한 선수가 같은 시즌에 여러 구단 기록을 보유하면 각각 표시됩니다. 현재는 이적 전후 기록을 자동 합산하지 않습니다.")

    with pitching_tab:
        if not (all_stats["record_type"] == "투수").any():
            st.info("등록된 투수 시즌 기록이 없습니다.")
        else:
            f1, f2, f3 = st.columns(3)
            selected_season = f1.selectbox("시즌", pitching_seasons, key="pitching_season")
            selected_league = f2.selectbox("리그", pitching_leagues, key="pitching_league")
            min_ip = f3.selectbox("최소 투구 이닝", [0, 30, 60, 100, 150], index=0, key="pitching_min_ip")
            metric_label = st.selectbox("순위 기준", list(analysis.PITCHING_METRICS), key="pitching_rank_metric")
            metric_field = analysis.PITCHING_METRICS[metric_label]
            ranked = analysis.prepare_pitching_leaderboard(
                all_stats, metric=metric_field, min_innings=min_ip,
                league=selected_league, season_year=selected_season,
            )
            if ranked.empty:
                st.info("선택한 조건을 충족하는 투수 기록이 없습니다. 최소 투구 이닝 또는 필터를 조정해 보세요.")
            else:
                direction = "낮을수록 우수" if metric_field in {"era", "whip"} else "높을수록 우수"
                st.caption(f"순위 기준: {metric_label} ({direction}). 투구 이닝은 아웃카운트 기준으로 최소 이닝을 판정합니다.")
                chart = ranked.head(10).copy()
                if metric_field == "innings_pitched":
                    chart_value = chart["innings_pitched"].map(analysis.innings_to_outs) / 3
                else:
                    chart_value = pd.to_numeric(chart[metric_field], errors="coerce")
                decimals = charts.metric_decimals(metric_field) if metric_field in {
                    "era", "whip", "innings_pitched"} else 0
                items = [
                    dict(
                        label=f"{int(row['rank'])}위 {row['player_name']} · {row['team'] or '-'}",
                        value=float(value),
                        value_text=charts.fmt_value(float(value), decimals),
                    )
                    for (_, row), value in zip(chart.iterrows(), chart_value)
                    if pd.notna(value)
                ]
                t.render(charts.rank_bars(
                    items,
                    note=f"{metric_label} 순위입니다 ({direction}). 막대 길이는 0부터 가장 큰 값까지의 "
                         "비율이며, 정확한 기록은 막대 오른쪽 숫자와 아래 표를 확인하세요.",
                ))
                labels = {
                    "rank": "순위", "player_name": "선수", "season_year": "시즌", "league": "리그",
                    "team": "구단", "games": "G", "innings_pitched": "IP", "era": "ERA",
                    "whip": "WHIP", "wins": "W", "losses": "L", "pitch_strikeouts": "SO", "saves": "SV",
                }
                t.df_table(ranked.rename(columns=labels))
                st.caption("한 선수가 같은 시즌에 여러 구단 기록을 보유하면 각각 표시됩니다. 현재는 이적 전후 기록을 자동 합산하지 않습니다.")


if __name__ == "__main__":
    render()
