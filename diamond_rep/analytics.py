"""Pandas 기반 선수 시즌 성적 분석 도구.

현재 버전은 데이터베이스에 수동 등록된 시즌 기록을 분석한다.
분석 대상은 BATTERY에 등록된 가상·수동 입력 시즌 기록이다.
"""
from __future__ import annotations

import re

import pandas as pd


BATTING_METRICS = {
    "OPS": "ops",
    "AVG": "avg",
    "OBP": "obp",
    "SLG": "slg",
    "홈런 (HR)": "home_runs",
    "타점 (RBI)": "rbi",
    "도루 (SB)": "stolen_bases",
    "삼진 (SO)": "strikeouts",
}

PITCHING_METRICS = {
    "ERA": "era",
    "WHIP": "whip",
    "탈삼진 (SO)": "pitch_strikeouts",
    "승리 (W)": "wins",
    "세이브 (SV)": "saves",
    "투구 이닝 (IP)": "innings_pitched",
    "볼넷 (BB)": "pitch_walks",
}

BATTING_DISPLAY_COLUMNS = [
    "rank", "player_name", "season_year", "league", "team", "games",
    "plate_appearances", "avg", "obp", "slg", "ops", "home_runs", "rbi",
]
PITCHING_DISPLAY_COLUMNS = [
    "rank", "player_name", "season_year", "league", "team", "games",
    "innings_pitched", "era", "whip", "wins", "losses", "pitch_strikeouts", "saves",
]

_IP_PATTERN = re.compile(r"^(?P<innings>\d+)(?:\.(?P<outs>[012]))?$")


def innings_to_outs(value) -> int | None:
    """야구 이닝 표기(예: 125.2)를 아웃카운트로 변환한다.

    125.1은 125와 1/3이닝, 125.2는 125와 2/3이닝을 의미한다.
    일반적인 소수점 숫자로 계산하면 안 된다.
    """
    if value is None or pd.isna(value) or str(value).strip() == "":
        return None
    match = _IP_PATTERN.fullmatch(str(value).strip())
    if not match:
        return None
    innings = int(match.group("innings"))
    outs = int(match.group("outs") or 0)
    return innings * 3 + outs


def outs_to_innings_decimal(outs: int | None) -> float | None:
    """아웃카운트를 차트용 실수 이닝으로 변환한다."""
    if outs is None:
        return None
    return outs / 3


def _filtered_records(
    stats: pd.DataFrame,
    record_type: str,
    league: str | None = None,
    season_year: int | None = None,
) -> pd.DataFrame:
    if stats is None or stats.empty:
        return pd.DataFrame()
    if "record_type" not in stats.columns:
        return pd.DataFrame()

    result = stats.loc[stats["record_type"] == record_type].copy()
    if league and league != "전체":
        result = result.loc[result["league"] == league]
    if season_year is not None:
        result = result.loc[pd.to_numeric(result["season_year"], errors="coerce") == int(season_year)]
    return result


def _numeric(series: pd.Series) -> pd.Series:
    return pd.to_numeric(series, errors="coerce")


def prepare_batting_leaderboard(
    stats: pd.DataFrame,
    metric: str = "ops",
    min_plate_appearances: int = 0,
    league: str | None = None,
    season_year: int | None = None,
) -> pd.DataFrame:
    """조건에 맞는 타자 시즌 기록을 지표 내림차순으로 정렬한다.

    반환값은 선수-시즌-구단 기록 단위다. 같은 시즌에 구단별 기록이
    여러 건이면 자동 합산하지 않고 별도 행으로 남긴다.
    """
    allowed = set(BATTING_METRICS.values())
    if metric not in allowed:
        raise ValueError(f"지원하지 않는 타격 지표입니다: {metric}")
    result = _filtered_records(stats, "타자", league, season_year)
    if result.empty or metric not in result.columns:
        return pd.DataFrame(columns=BATTING_DISPLAY_COLUMNS)

    result[metric] = _numeric(result[metric])
    pa = _numeric(result.get("plate_appearances", pd.Series(index=result.index, dtype=float))).fillna(0)
    result = result.loc[(result[metric].notna()) & (pa >= int(min_plate_appearances))].copy()
    if result.empty:
        return pd.DataFrame(columns=BATTING_DISPLAY_COLUMNS)

    result["rank"] = result[metric].rank(method="min", ascending=False).astype(int)
    result = result.sort_values([metric, "player_name"], ascending=[False, True], kind="stable")
    for column in BATTING_DISPLAY_COLUMNS:
        if column not in result.columns:
            result[column] = pd.NA
    return result[BATTING_DISPLAY_COLUMNS].reset_index(drop=True)


def prepare_pitching_leaderboard(
    stats: pd.DataFrame,
    metric: str = "era",
    min_innings: int = 0,
    league: str | None = None,
    season_year: int | None = None,
) -> pd.DataFrame:
    """조건에 맞는 투수 시즌 기록을 정렬한다.

    ERA와 WHIP은 낮을수록 우선하며, 그 외 지표는 높을수록 우선한다.
    최소 이닝 기준은 야구 이닝 표기를 아웃카운트로 변환해 판정한다.
    """
    allowed = set(PITCHING_METRICS.values())
    if metric not in allowed:
        raise ValueError(f"지원하지 않는 투구 지표입니다: {metric}")
    result = _filtered_records(stats, "투수", league, season_year)
    if result.empty or metric not in result.columns:
        return pd.DataFrame(columns=PITCHING_DISPLAY_COLUMNS)

    ip_values = result.get("innings_pitched", pd.Series(index=result.index, dtype=object))
    result["_innings_outs"] = ip_values.map(innings_to_outs)
    # 최소 이닝 조건을 걸었거나 IP 자체를 순위 지표로 고른 경우에만
    # 투구 이닝이 없는 행을 제외한다.
    if int(min_innings) > 0 or metric == "innings_pitched":
        result = result.loc[result["_innings_outs"].notna()].copy()
        result = result.loc[result["_innings_outs"] >= int(min_innings) * 3].copy()
    if result.empty:
        return pd.DataFrame(columns=PITCHING_DISPLAY_COLUMNS)

    if metric == "innings_pitched":
        result["_metric_value"] = result["_innings_outs"] / 3
    else:
        result["_metric_value"] = _numeric(result[metric])
    result = result.loc[result["_metric_value"].notna()].copy()
    if result.empty:
        return pd.DataFrame(columns=PITCHING_DISPLAY_COLUMNS)

    ascending = metric in {"era", "whip"}
    result["rank"] = result["_metric_value"].rank(method="min", ascending=ascending).astype(int)
    result = result.sort_values(
        ["_metric_value", "player_name"], ascending=[ascending, True], kind="stable"
    )
    for column in PITCHING_DISPLAY_COLUMNS:
        if column not in result.columns:
            result[column] = pd.NA
    return result[PITCHING_DISPLAY_COLUMNS].reset_index(drop=True)


def prepare_player_trend(
    stats: pd.DataFrame,
    player_id: int,
    record_type: str,
    metric: str,
) -> pd.DataFrame:
    """선수 한 명의 시즌별 지표 추이를 차트와 표에 사용할 형태로 만든다."""
    metric_map = BATTING_METRICS if record_type == "타자" else PITCHING_METRICS
    if record_type not in {"타자", "투수"}:
        raise ValueError("기록 유형은 타자 또는 투수여야 합니다.")
    if metric not in metric_map:
        raise ValueError(f"지원하지 않는 지표입니다: {metric}")

    result = _filtered_records(stats, record_type)
    if result.empty or "player_id" not in result.columns:
        return pd.DataFrame(columns=["period", "season_year", "league", "team", "value"])
    result = result.loc[pd.to_numeric(result["player_id"], errors="coerce") == int(player_id)].copy()
    field = metric_map[metric]
    if result.empty or field not in result.columns:
        return pd.DataFrame(columns=["period", "season_year", "league", "team", "value"])

    if field == "innings_pitched":
        result["value"] = result[field].map(innings_to_outs).map(outs_to_innings_decimal)
    else:
        result["value"] = _numeric(result[field])
    result["season_year"] = _numeric(result["season_year"])
    result = result.loc[result["value"].notna() & result["season_year"].notna()].copy()
    if result.empty:
        return pd.DataFrame(columns=["period", "season_year", "league", "team", "value"])

    result["team"] = result.get("team", pd.Series(index=result.index, dtype=object)).fillna("")
    result["league"] = result.get("league", pd.Series(index=result.index, dtype=object)).fillna("")
    result["period"] = result.apply(
        lambda row: f"{int(row['season_year'])} · {row['league']} · {row['team'] or '구단 미입력'}",
        axis=1,
    )
    return result.sort_values(["season_year", "league", "team"], kind="stable")[[
        "period", "season_year", "league", "team", "value"
    ]].reset_index(drop=True)
