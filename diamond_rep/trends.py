"""선수 시즌별 경기력 변화 분석 (v0.5.4).

같은 선수의 동일 리그·데이터 출처·합성/실데이터 구분 안에서 시즌을 비교한다.
팀별 분할 기록은 자동 합산하지 않고 표본이 가장 큰 한 행을 사용한다.
"""
from __future__ import annotations

from typing import Any

import pandas as pd

from .analytics import innings_to_outs


BATTER_METRICS = {
    "OPS": ("ops", "higher", 0.015),
    "출루율 (OBP)": ("obp", "higher", 0.010),
    "장타율 (SLG)": ("slg", "higher", 0.015),
    "타율 (AVG)": ("avg", "higher", 0.010),
    "홈런/600PA": ("hr_per_600_pa", "higher", 0.5),
    "볼넷 비율 (BB%)": ("bb_pct", "higher", 0.5),
    "삼진 비율 (K%)": ("k_pct", "lower", 0.5),
}
PITCHER_METRICS = {
    "평균자책점 (ERA)": ("era", "lower", 0.15),
    "이닝당 출루 허용 (WHIP)": ("whip", "lower", 0.04),
    "9이닝당 탈삼진 (K/9)": ("k_per_9", "higher", 0.25),
    "9이닝당 볼넷 (BB/9)": ("bb_per_9", "lower", 0.20),
    "탈삼진/볼넷 (K/BB)": ("k_bb_ratio", "higher", 0.15),
}


def _num(value: Any) -> float | None:
    if value is None or pd.isna(value) or str(value).strip() == "":
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if pd.notna(number) else None


def _sample(row: pd.Series, record_type: str) -> float | None:
    if record_type == "타자":
        return _num(row.get("plate_appearances"))
    outs = innings_to_outs(row.get("innings_pitched"))
    return outs / 3 if outs is not None else None


def _values(row: pd.Series, record_type: str) -> dict[str, float | None]:
    if record_type == "타자":
        pa = _num(row.get("plate_appearances"))
        walks = _num(row.get("walks"))
        strikeouts = _num(row.get("strikeouts"))
        home_runs = _num(row.get("home_runs"))
        return {
            "ops": _num(row.get("ops")),
            "obp": _num(row.get("obp")),
            "slg": _num(row.get("slg")),
            "avg": _num(row.get("avg")),
            "hr_per_600_pa": (home_runs * 600 / pa) if pa and home_runs is not None else None,
            "bb_pct": (walks * 100 / pa) if pa and walks is not None else None,
            "k_pct": (strikeouts * 100 / pa) if pa and strikeouts is not None else None,
        }

    outs = innings_to_outs(row.get("innings_pitched"))
    innings = outs / 3 if outs else None
    strikeouts = _num(row.get("pitch_strikeouts"))
    walks = _num(row.get("pitch_walks"))
    return {
        "era": _num(row.get("era")),
        "whip": _num(row.get("whip")),
        "k_per_9": (strikeouts * 9 / innings) if innings and strikeouts is not None else None,
        "bb_per_9": (walks * 9 / innings) if innings and walks is not None else None,
        "k_bb_ratio": (strikeouts / walks) if walks and strikeouts is not None else None,
    }


def _format(metric: str, value: float | None) -> str:
    if value is None:
        return "자료 없음"
    if metric in {"ops", "obp", "slg", "avg"}:
        return f"{value:.3f}"
    if metric in {"bb_pct", "k_pct"}:
        return f"{value:.1f}%"
    if metric in {"era", "whip", "k_per_9", "bb_per_9", "k_bb_ratio"}:
        return f"{value:.2f}"
    return f"{value:,.1f}"


def _trend_direction(change: float, direction: str, tolerance: float) -> str:
    if abs(change) <= tolerance:
        return "보합"
    improved = change > 0 if direction == "higher" else change < 0
    return "개선" if improved else "하락"


def build_season_trend_report(
    stats: pd.DataFrame,
    player_id: int,
    record_type: str,
    *,
    min_pa: int = 100,
    min_ip: float = 30,
) -> dict[str, Any]:
    """선수의 시즌별 성적 및 직전 등록 시즌 대비 변화량을 반환한다."""
    if record_type not in {"타자", "투수"}:
        raise ValueError("기록 유형은 타자 또는 투수여야 합니다.")
    if stats is None or stats.empty:
        raise ValueError("분석할 시즌 기록이 없습니다.")
    required_columns = {"player_id", "season_year", "record_type"}
    if not required_columns.issubset(stats.columns):
        raise ValueError("시즌 기록에 필수 컬럼이 없습니다.")

    frame = stats.loc[
        (pd.to_numeric(stats["player_id"], errors="coerce") == int(player_id))
        & (stats["record_type"].astype(str) == record_type)
    ].copy()
    if frame.empty:
        raise ValueError("선택한 선수의 시즌 기록을 찾을 수 없습니다.")

    frame["season_year"] = pd.to_numeric(frame["season_year"], errors="coerce")
    frame = frame.loc[frame["season_year"].notna()].copy()
    # 하나의 추세가 서로 다른 리그나 출처의 기록을 섞지 않도록 가장 최근 기록의 집단에 고정한다.
    frame = frame.sort_values(["season_year", "stat_id"] if "stat_id" in frame.columns else ["season_year"], kind="stable")
    latest = frame.iloc[-1]
    league = str(latest.get("league") or "")
    source = str(latest.get("data_source") or "manual")
    is_synthetic = int(_num(latest.get("is_synthetic")) or 0)
    if "league" in frame.columns:
        frame = frame.loc[frame["league"].fillna("").astype(str) == league].copy()
    if "data_source" in frame.columns:
        frame = frame.loc[frame["data_source"].fillna("manual").astype(str) == source].copy()
    if "is_synthetic" in frame.columns:
        frame = frame.loc[pd.to_numeric(frame["is_synthetic"], errors="coerce").fillna(0).astype(int) == is_synthetic].copy()

    # 같은 선수·시즌의 팀별 분할 기록은 임의로 합산하지 않고 가장 큰 표본 한 행만 사용한다.
    frame["_sample"] = frame.apply(lambda row: _sample(row, record_type), axis=1)
    frame = frame.sort_values(["season_year", "_sample"], ascending=[True, False], kind="stable")
    duplicate_seasons = frame["season_year"].duplicated(keep="first").any()
    frame = frame.drop_duplicates(subset=["season_year"], keep="first").copy()
    frame = frame.sort_values("season_year", kind="stable")

    required_sample = float(min_pa if record_type == "타자" else min_ip)
    metric_defs = BATTER_METRICS if record_type == "타자" else PITCHER_METRICS
    rows: list[dict[str, Any]] = []
    for _, row in frame.iterrows():
        sample = _num(row.get("_sample"))
        sample_ok = sample is not None and sample >= required_sample
        values = _values(row, record_type)
        entry: dict[str, Any] = {
            "season_year": int(row["season_year"]),
            "team": str(row.get("team") or ""),
            "league": league,
            "sample_size": sample,
            "sample_ok": sample_ok,
            "sample_display": (f"{sample:,.0f} PA" if record_type == "타자" and sample is not None
                               else f"{sample:.1f} IP" if sample is not None else "자료 없음"),
        }
        entry.update(values)
        rows.append(entry)

    season_frame = pd.DataFrame(rows)
    usable = season_frame.loc[season_frame["sample_ok"]].copy() if not season_frame.empty else season_frame
    changes: list[dict[str, Any]] = []
    if len(usable) >= 2:
        previous, current = usable.iloc[-2], usable.iloc[-1]
        previous_year, current_year = int(previous["season_year"]), int(current["season_year"])
        for label, (key, direction, tolerance) in metric_defs.items():
            old, new = _num(previous.get(key)), _num(current.get(key))
            if old is None or new is None:
                continue
            difference = new - old
            pct_change = (difference / abs(old) * 100) if old != 0 else None
            trend = _trend_direction(difference, direction, tolerance)
            changes.append({
                "metric": label,
                "key": key,
                "previous_year": previous_year,
                "current_year": current_year,
                "previous_value": old,
                "current_value": new,
                "previous_display": _format(key, old),
                "current_display": _format(key, new),
                "change": difference,
                "change_display": f"{difference:+.3f}" if key in {"ops", "obp", "slg", "avg"} else f"{difference:+.2f}",
                "change_pct": pct_change,
                "direction": trend,
            })

    if len(usable) < 2:
        summary = "추세 판정 보류"
        summary_detail = "비교 가능한 최소 표본 시즌이 2개 이상 필요합니다."
    elif record_type == "타자":
        primary = next((x for x in changes if x["key"] == "ops"), None)
        if primary is None:
            summary, summary_detail = "추세 판정 보류", "OPS 비교에 필요한 기록이 부족합니다."
        else:
            summary = {"개선": "상승세", "하락": "하락세", "보합": "보합"}[primary["direction"]]
            summary_detail = f"핵심 지표 OPS: {primary['previous_display']} → {primary['current_display']}"
    else:
        core = [x for x in changes if x["key"] in {"era", "whip"}]
        directions = [x["direction"] for x in core]
        if len(directions) < 2:
            summary, summary_detail = "추세 판정 보류", "ERA와 WHIP을 함께 비교할 기록이 부족합니다."
        elif all(x == "개선" for x in directions):
            summary, summary_detail = "상승세", "ERA와 WHIP이 모두 개선되었습니다."
        elif all(x == "하락" for x in directions):
            summary, summary_detail = "하락세", "ERA와 WHIP이 모두 악화되었습니다."
        elif all(x == "보합" for x in directions):
            summary, summary_detail = "보합", "ERA와 WHIP에서 큰 변화가 확인되지 않았습니다."
        else:
            summary, summary_detail = "지표 혼조", "ERA와 WHIP의 변화 방향이 서로 다릅니다."

    notes = [
        f"비교 범위: {league or '리그 미입력'} · {source} · {'가상 데이터' if is_synthetic else '일반 등록 데이터'}.",
        f"최소 표본 기준: {'타자 ' + str(int(required_sample)) + ' PA' if record_type == '타자' else '투수 ' + str(required_sample) + ' IP'}.",
        "상승세·하락세는 등록된 시즌 기록의 지표 변화만 요약하며 미래 성적을 예측하지 않습니다.",
    ]
    if duplicate_seasons:
        notes.append("동일 시즌에 여러 팀 기록이 있어 표본이 가장 큰 한 행만 사용했습니다. 팀별 기록은 합산하지 않았습니다.")
    if len(usable) < len(season_frame):
        notes.append("최소 표본에 미달한 시즌은 추세 판정에서 제외했습니다.")
    if len(usable) >= 2 and int(usable.iloc[-1]["season_year"]) - int(usable.iloc[-2]["season_year"]) > 1:
        notes.append("최근 비교 시즌 사이에 공백이 있어 연속 시즌 변화가 아닙니다.")

    return {
        "player_id": int(player_id),
        "player_name": str(latest.get("player_name") or "선수"),
        "record_type": record_type,
        "league": league,
        "data_source": source,
        "is_synthetic": bool(is_synthetic),
        "summary": summary,
        "summary_detail": summary_detail,
        "season_rows": season_frame.drop(columns=["sample_ok"], errors="ignore"),
        "usable_seasons": int(len(usable)),
        "required_sample": required_sample,
        "changes": pd.DataFrame(changes),
        "notes": notes,
    }
