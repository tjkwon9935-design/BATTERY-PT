"""CRM 선수의 성적을 사전 저장한 연도별 리그 평균과 비교해 쉽게 설명한다."""
from __future__ import annotations

import os

import pandas as pd
import streamlit as st

from diamond_rep import theme as t
from views import ai_report_ui

from diamond_rep import ai_reports, charts, repository as repo, trends, analysis_roster
from diamond_rep.analysis_pools import choose_season_record
from diamond_rep import league_averages
from diamond_rep.demo_mode import AI_DISABLED_MESSAGE, ai_enabled


BATTER_CARDS = [
    ("타율", "avg", "%.3f"),
    ("출루율", "obp", "%.3f"),
    ("장타율", "slg", "%.3f"),
    ("OPS", "ops", "%.3f"),
    ("홈런", "home_runs", "%d"),
    ("타석", "plate_appearances", "%d"),
]
PITCHER_CARDS = [
    ("평균자책점", "era", "%.2f"),
    ("WHIP", "whip", "%.2f"),
    ("승리", "wins", "%d"),
    ("탈삼진", "pitch_strikeouts", "%d"),
    ("투구 이닝", "innings_pitched", "{}"),
    ("세이브", "saves", "%d"),
]


def _configured_value(name: str) -> str:
    if not ai_enabled():
        return ""
    value = os.getenv(name, "")
    if value:
        return value
    try:
        return str(st.secrets.get(name, "") or "")
    except Exception:
        return ""


def _display(value, fmt: str) -> str:
    if value is None or pd.isna(value) or str(value).strip() == "":
        return "-"
    try:
        return fmt.format(value) if fmt == "{}" else fmt % value
    except (TypeError, ValueError):
        return str(value)


def _numeric(value):
    try:
        if value is None or pd.isna(value):
            return None
        return float(value)
    except (TypeError, ValueError):
        return None


def _player_metric_values(row: pd.Series, record_type: str) -> dict:
    """CRM에 저장된 선수 원자료에서 사전 저장된 리그 평균과 비교할 지표를 만든다."""
    result = row.to_dict()
    if record_type == "타자":
        pa = _numeric(result.get("plate_appearances"))
        strikeouts = _numeric(result.get("strikeouts"))
        if result.get("strikeout_rate") is None and pa and strikeouts is not None:
            result["strikeout_rate"] = strikeouts / pa * 100
        return result

    outs = league_averages.innings_to_outs(result.get("innings_pitched"))
    if outs is None:
        outs = _numeric(result.get("outs"))
    earned_runs = _numeric(result.get("earned_runs"))
    hits_allowed = _numeric(result.get("hits_allowed"))
    walks = _numeric(result.get("pitch_walks"))
    strikeouts = _numeric(result.get("pitch_strikeouts"))
    if result.get("era") is None and outs and earned_runs is not None:
        result["era"] = earned_runs * 27 / outs
    if result.get("whip") is None and outs and hits_allowed is not None and walks is not None:
        result["whip"] = (hits_allowed + walks) / (outs / 3)
    if result.get("k_per_9") is None and outs and strikeouts is not None:
        result["k_per_9"] = strikeouts * 27 / outs
    if result.get("bb_per_9") is None and outs and walks is not None:
        result["bb_per_9"] = walks * 27 / outs
    return result


def _build_player_history(
    stats: pd.DataFrame, player_id: int, league: str, record_type: str,
    selected_row: pd.Series | None = None,
) -> pd.DataFrame:
    history = stats.loc[
        (pd.to_numeric(stats["player_id"], errors="coerce") == int(player_id))
        & (stats["league"].fillna("").astype(str) == league)
        & (stats["record_type"].astype(str) == record_type)
    ].copy()
    # 같은 선수에게 수동 입력과 외부 수집 기록이 모두 있더라도 한 추세 안에 섞지 않는다.
    if selected_row is not None:
        selected_source = str(selected_row.get("data_source") or "manual")
        selected_synthetic = int(selected_row.get("is_synthetic") or 0)
        if "data_source" in history.columns:
            history = history.loc[history["data_source"].fillna("manual").astype(str) == selected_source]
        if "is_synthetic" in history.columns:
            history = history.loc[
                pd.to_numeric(history["is_synthetic"], errors="coerce").fillna(0).astype(int) == selected_synthetic
            ]
    if history.empty:
        return history
    chosen = []
    for _, season_rows in history.groupby("season_year", dropna=True):
        row = choose_season_record(season_rows, record_type)
        if row is not None:
            chosen.append(row.to_dict())
    return pd.DataFrame(chosen).sort_values("season_year") if chosen else pd.DataFrame()


def _render_player_cards(row: pd.Series, record_type: str) -> None:
    definitions = BATTER_CARDS if record_type == "타자" else PITCHER_CARDS
    st.markdown("**이번 시즌 주요 기록**")
    cols = st.columns(3)
    for index, (label, key, fmt) in enumerate(definitions):
        cols[index % 3].metric(label, _display(row.get(key), fmt))


def _render_trend(history: pd.DataFrame, player_id: int, record_type: str) -> None:
    t.section_title("최근 성적 변화")
    if history.empty or len(history) < 2:
        st.info("시즌별 변화를 보려면 같은 선수의 서로 다른 시즌 기록이 2개 이상 필요합니다.")
        return
    try:
        report = trends.build_season_trend_report(history, int(player_id), record_type)
    except ValueError as exc:
        st.info(str(exc))
        return

    st.markdown(f"**{report['summary']}**")
    st.write(report["summary_detail"])
    metric_map = trends.BATTER_METRICS if record_type == "타자" else trends.PITCHER_METRICS
    metric_label = st.selectbox("변화를 볼 기록", list(metric_map), key=f"league_trend_metric_{player_id}_{record_type}")
    metric_key, direction, _threshold = metric_map[metric_label]
    chart_rows = report["season_rows"].loc[:, ["season_year", metric_key]].dropna().copy()
    if chart_rows.empty:
        st.caption("선택한 기록이 등록된 시즌이 없습니다.")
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
    with st.expander("시즌별 기록 자세히 보기"):
        cols = [c for c in ("season_year", "sample_display", "avg", "obp", "slg", "ops", "era", "whip") if c in report["season_rows"].columns]
        labels = {"season_year": "시즌", "sample_display": "기록량", "avg": "타율", "obp": "출루율", "slg": "장타율", "ops": "OPS", "era": "평균자책점", "whip": "WHIP"}
        t.df_table(report["season_rows"][cols].rename(columns=labels))


def _cached_player_comparison(
    player: dict, player_row: pd.Series, record_type: str, league: str, season: int,
):
    """저장된 리그 평균이 있을 때만 비교 결과를 반환한다."""
    snapshot = league_averages.get_snapshot(league, int(season))
    if not snapshot or not snapshot.get("coverage_complete"):
        return None, snapshot
    average = league_averages.calculate_position_average(snapshot, record_type)
    comparison = league_averages.build_player_comparison(
        _player_metric_values(player_row, record_type), average
    )
    return comparison, snapshot


def _comparison_bars(comparison: dict) -> str:
    """실제 계산된 선수 값과 리그 평균만으로 비교 막대를 만든다.

    막대는 리그 평균(가운데)에서 좋으면 오른쪽, 아쉬우면 왼쪽으로
    뻗어 차이 크기가 그대로 보인다. 판정(favorable)은 기존 분석
    모듈 결과를 그대로 넘긴다.
    """
    items = [
        dict(
            label=item["label"],
            player_value=float(item["player_value"]),
            average_value=float(item["average_value"]),
            higher_is_better=bool(item["higher_is_better"]),
            favorable=item["favorable"],
            decimals=charts.metric_decimals(item["key"]),
        )
        for item in comparison["metrics"]
    ]
    return charts.league_compare_bars(items)


def _comparison_points(comparison: dict) -> str:
    points = []
    for item in comparison["metrics"]:
        if item["favorable"] is True:
            points.append(("success", item["comparison"], None))
        elif item["favorable"] is False:
            points.append(("warn", item["comparison"], None))
        else:
            points.append(("muted", item["comparison"], None))
    return t.point_list(points)


def _render_league_comparison(
    player: dict,
    player_row: pd.Series,
    record_type: str,
    league: str,
    season: int,
) -> None:
    if league not in league_averages.LEAGUE_CODES:
        st.info(
            f"{league} 선수의 현재 성적과 시즌 변화는 확인할 수 있습니다. "
            "다만 이 버전에는 해당 리그의 사전 조사된 연도별 평균 DB가 없어 평균 비교는 제공하지 않습니다."
        )
        return

    snapshot = league_averages.get_snapshot(league, int(season))
    if not snapshot:
        st.info(
            f"{league} {season}시즌 리그 평균이 로컬 DB에 등록되어 있지 않습니다. "
            "이 화면에서는 외부 API를 호출하지 않습니다."
        )
        return

    try:
        average = league_averages.calculate_position_average(snapshot, record_type)
        comparison = league_averages.build_player_comparison(
            _player_metric_values(player_row, record_type), average
        )
    except league_averages.LeagueAverageError as exc:
        st.warning(str(exc))
        return

    st.caption(
        f"비교 기준: {league} {season}시즌 정규시즌 리그 평균 · "
        "DB 사전 저장 자료 · 포지션별 평균 아님"
    )
    st.markdown(f"### {comparison['summary']}")
    if int(player.get("is_synthetic") or 0):
        st.info("이 선수와 시즌 기록은 시연용 가상 데이터입니다. 아래 비교는 분석 화면의 작동 예시이며 실제 선수 평가가 아닙니다.")
    bar_col, point_col = st.columns([1.4, 1], gap="large")
    with bar_col:
        t.card("리그 평균과 비교", _comparison_bars(comparison))
    with point_col:
        t.card("강점과 살펴볼 부분", _comparison_points(comparison))

    with st.expander("기록과 평균 비교 자세히 보기"):
        detail = pd.DataFrame([
            {"기록": item["label"], "선수 기록": item["player_value"], "리그 평균": item["average_value"]}
            for item in comparison["metrics"]
        ])
        t.df_table(detail)
        st.caption(f"비교 대상: {comparison['league']} {comparison['season_year']}시즌의 리그 전체 평균")
        st.caption(average.get("note") or "포지션별 평균이 아닌 리그 전체 평균입니다.")
        st.caption(f"자료 확인일: {average.get('fetched_at') or '-'}")
        for url in comparison.get("source_urls", [])[:8]:
            st.markdown(f"- [통계 출처]({url})")

    ai_text = st.session_state.get(f"league_average_ai_{player['player_id']}_{season}")
    with st.expander("AI가 쉽게 설명하기", expanded=False):
        t.note("위 리그 평균 비교 결과만 AI에 전달해 쉬운 문장으로 바꿉니다. AI가 기록을 새로 계산하지 않습니다.")
        ai_report_ui.scope_badges(
            ["리그 평균 비교 결과", f"{league} {season}시즌 기준"],
            ["계약·협상 금액", "메모", "연락처"],
        )
        if not ai_enabled():
            st.info(AI_DISABLED_MESSAGE)
        else:
            provider = st.selectbox("AI 제공자", ["Gemini", "Groq"], key=f"league_avg_ai_provider_{player['player_id']}")
            env_name = "GEMINI_API_KEY" if provider == "Gemini" else "GROQ_API_KEY"
            api_key = _configured_value(env_name)
            entered_ai_key = st.text_input(
                "AI API 키", type="password", placeholder="직접 입력하거나 환경 변수에 설정하세요.",
                key=f"league_avg_ai_key_{provider}",
            )
            if st.button("분석 결과를 문장으로 정리", key=f"league_avg_ai_run_{player['player_id']}_{season}"):
                final_key = entered_ai_key.strip() or api_key
                if not final_key:
                    st.error("AI API 키를 입력하거나 환경 변수에 설정해 주세요.")
                else:
                    try:
                        with st.spinner("비교 결과를 쉬운 문장으로 정리하고 있습니다..."):
                            result = ai_reports.generate_league_average_explanation(provider, final_key, comparison)
                        ai_text = result.text
                        st.session_state[f"league_average_ai_{player['player_id']}_{season}"] = ai_text
                        st.session_state[f"league_average_ai_model_{player['player_id']}_{season}"] = result.model
                    except (ValueError, ai_reports.AIReportError) as exc:
                        st.error(str(exc))
            if ai_text:
                model = st.session_state.get(f"league_average_ai_model_{player['player_id']}_{season}")
                ai_report_ui.meta_card([
                    ("선수", player.get("name")),
                    ("비교 기준", f"{league} {season}시즌 리그 평균"),
                    ("사용 모델", model or "-"),
                    ("설명 성격", "AI 의견 초안 (위 비교 수치가 근거)"),
                ], title="AI 설명 정보")
                ai_report_ui.report_body(ai_text, key=f"ai-report-body-league-{player['player_id']}-{season}")


def render() -> None:
    st.title("선수 분석")
    st.caption("관리 중인 선수의 기록을 리그 평균과 비교하고, 최근 성적 변화도 함께 확인합니다.")

    players = analysis_roster.filter_analysis_players(repo.list_players())
    all_stats = repo.list_season_stats()
    if players.empty or all_stats.empty:
        st.info("분석할 선수와 시즌 기록을 먼저 등록해 주세요.")
        t.safe_page_link("views/agency_management.py", label="에이전시 관리로 이동", icon=":material/database:")
        return

    stats = analysis_roster.filter_analysis_stats(all_stats, players)
    stats = stats.merge(
        players[["player_id", "name", "original_name", "position", "league", "is_synthetic"]],
        on="player_id", how="inner", suffixes=("", "_profile"),
    )
    if stats.empty:
        st.info("현재 관리 중인 선수에게 등록된 시즌 기록이 없습니다. 선수 상세 화면에서 기록을 등록해 주세요.")
        t.safe_page_link("views/agency_management.py", label="에이전시 관리로 이동", icon=":material/database:")
        return

    # 비지원 리그(아마추어·마이너리그·독립리그)도 현재 성적과 시즌 추세는 확인한다.
    # 리그 평균 비교만 KBO·NPB·MLB에 한해 별도 안내한다.
    stats["choice_label"] = stats.apply(
        lambda row: (
            f"{row['name']} · {row['league']} · {int(row['season_year'])}시즌 · {row['record_type']}"
            + (" · 가상 선수" if int(row.get("is_synthetic") or 0) else "")
        ), axis=1,
    )
    options = stats.sort_values(["season_year", "name", "record_type"], ascending=[False, True, True], kind="stable")
    player_ids = options["player_id"].astype(int).drop_duplicates().tolist()
    selected_player_id = st.selectbox(
        "선수", player_ids,
        format_func=lambda value: str(options.loc[options["player_id"] == value, "choice_label"].iloc[0]).split(" · ")[0]
        + " · " + str(options.loc[options["player_id"] == value, "league"].iloc[0])
        + (" · 가상 선수" if int(options.loc[options["player_id"] == value, "is_synthetic"].iloc[0] or 0) else ""),
        key="league_analysis_player",
    )
    player_rows = options.loc[pd.to_numeric(options["player_id"], errors="coerce") == int(selected_player_id)].copy()
    seasons = sorted(pd.to_numeric(player_rows["season_year"], errors="coerce").dropna().astype(int).unique(), reverse=True)
    season = st.selectbox("시즌", seasons, key=f"league_analysis_season_{selected_player_id}")
    season_rows = player_rows.loc[pd.to_numeric(player_rows["season_year"], errors="coerce") == int(season)]
    record_types = sorted(season_rows["record_type"].astype(str).unique())
    record_type = st.radio("기록 종류", record_types, horizontal=True, key=f"league_analysis_type_{selected_player_id}_{season}")
    selected_candidates = season_rows.loc[season_rows["record_type"].astype(str) == record_type]
    selected_row = choose_season_record(selected_candidates, record_type)
    if selected_row is None:
        st.info("선택한 시즌의 기록이 없습니다.")
        return

    player = repo.get_player(int(selected_player_id)) or {}
    league = str(selected_row.get("league") or "")
    position = str(player.get("position") or "포지션 미입력")
    try:
        hero_comparison, _hero_snapshot = _cached_player_comparison(
            player, selected_row, record_type, league, int(season)
        )
    except league_averages.LeagueAverageError:
        hero_comparison = None
    verdict = hero_comparison["summary"] if hero_comparison else None
    verdict_sub = "해석 먼저, 수치는 근거로" if verdict else "리그 평균 비교 자료가 없어 해석을 보류합니다"
    t.hero_header(
        player.get("name", "선수"), player.get("portrait_key"),
        f"{position} · {selected_row.get('team') or league} · {season}시즌 {record_type} 기록",
        verdict=verdict, verdict_sub=verdict_sub,
    )
    if int(player.get("is_synthetic") or 0):
        st.info("이 선수는 시연용 가상 선수입니다. 실제 선수의 기록이나 계약 근거로 사용하면 안 됩니다.")

    current_tab, trend_tab, average_tab = st.tabs(["현재 성적", "시즌 변화", "리그 평균 비교"])
    with current_tab:
        try:
            cached_comparison, cached_snapshot = _cached_player_comparison(
                player, selected_row, record_type, league, int(season)
            )
        except league_averages.LeagueAverageError:
            cached_comparison, cached_snapshot = None, None
        _render_player_cards(selected_row, record_type)
        if cached_comparison:
            st.markdown(f"### {cached_comparison['summary']}")
            bar_col, point_col = st.columns([1.4, 1], gap="large")
            with bar_col:
                t.card("리그 평균과 비교", _comparison_bars(cached_comparison))
            with point_col:
                t.card("강점과 살펴볼 부분", _comparison_points(cached_comparison))
            st.caption("비교 기준은 DB에 사전 저장된 같은 리그·시즌의 전체 리그 평균입니다.")
        elif league not in league_averages.LEAGUE_CODES:
            st.info("현재 성적은 표시됩니다. 선택한 리그는 연도별 평균 DB가 없어 평균 비교는 제공하지 않습니다.")
        else:
            st.info("현재 성적은 표시됩니다. 해당 연도 리그 평균은 DB 자료에서 별도로 비교할 수 있습니다.")
    history = _build_player_history(stats, int(selected_player_id), league, record_type, selected_row)
    with trend_tab:
        _render_trend(history, int(selected_player_id), record_type)
    with average_tab:
        _render_league_comparison(player, selected_row, record_type, league, int(season))


