"""Player Analysis에서 선택할 수 있는 초기 CRM 선수 8명을 일관되게 제한한다."""
from __future__ import annotations

import pandas as pd


ANALYSIS_ROSTER_NAMES = (
    "강시우", "윤태건", "서도현", "임재혁",
    "배준영", "조민석", "Marcus Lee", "문성우",
)


def filter_analysis_players(players: pd.DataFrame) -> pd.DataFrame:
    """초기 CRM 관리 선수 8명만 반환한다.

    SEED-DEMO 식별자를 우선 사용하고, 과거 DB 호환을 위해 기본 선수 이름도
    보조 식별자로 사용한다. 새로 등록한 외부/일반 선수는 분석 대상에 포함하지 않는다.
    """
    if players is None or players.empty:
        return players.copy() if isinstance(players, pd.DataFrame) else pd.DataFrame()

    names = players.get("name", pd.Series("", index=players.index)).fillna("").astype(str)
    codes = players.get("synthetic_code", pd.Series("", index=players.index)).fillna("").astype(str)
    is_roster_seed = codes.str.startswith("SEED-DEMO-")
    is_roster_name = names.isin(ANALYSIS_ROSTER_NAMES) & codes.eq("")
    mask = is_roster_seed | is_roster_name
    if "agency_status" in players.columns:
        mask &= players["agency_status"].fillna("").astype(str).eq("관리 중")
    result = players.loc[mask].copy()
    return result.sort_values("name", kind="stable").reset_index(drop=True)


def filter_analysis_stats(stats: pd.DataFrame, players: pd.DataFrame) -> pd.DataFrame:
    """초기 CRM 관리 선수 8명에게 연결된 시즌 기록만 반환한다."""
    if stats is None or stats.empty:
        return stats.copy() if isinstance(stats, pd.DataFrame) else pd.DataFrame()
    roster = filter_analysis_players(players)
    if roster.empty or "player_id" not in roster.columns or "player_id" not in stats.columns:
        return stats.iloc[0:0].copy()
    allowed_ids = set(pd.to_numeric(roster["player_id"], errors="coerce").dropna().astype(int))
    stat_ids = pd.to_numeric(stats["player_id"], errors="coerce")
    return stats.loc[stat_ids.isin(allowed_ids)].copy()
