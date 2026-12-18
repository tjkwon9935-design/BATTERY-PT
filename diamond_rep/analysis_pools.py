"""분석 화면에서 출처가 다른 기록을 나누는 간단한 도구."""
from __future__ import annotations

import pandas as pd


def choose_season_record(rows: pd.DataFrame, record_type: str) -> pd.Series | None:
    """같은 선수·시즌의 구단별 기록이 여러 개면 표본이 가장 큰 한 행을 고른다."""
    if rows is None or rows.empty:
        return None
    frame = rows.copy()
    if record_type == "타자":
        sample = pd.to_numeric(frame.get("plate_appearances"), errors="coerce").fillna(-1)
    elif record_type == "투수":
        from .analytics import innings_to_outs
        sample = frame.get("innings_pitched", pd.Series(index=frame.index, dtype=object)).map(
            lambda value: innings_to_outs(value) if pd.notna(value) else None
        )
        sample = pd.to_numeric(sample, errors="coerce").fillna(-1)
    else:
        raise ValueError("기록 유형은 타자 또는 투수여야 합니다.")
    frame["_sample_for_selection"] = sample
    frame = frame.sort_values(["_sample_for_selection", "stat_id"], ascending=[False, True], kind="stable")
    return frame.iloc[0].drop(labels=["_sample_for_selection"], errors="ignore")
