"""사전에 조사해 SQLite에 저장한 시즌별 리그 평균을 조회한다.

이 모듈은 외부 네트워크/API를 호출하지 않는다. KBO·NPB·MLB의 리그 전체 평균을
season/league/type 키로 DB에서 읽으며, 포지션별 평균으로 오인하지 않도록 명시한다.
"""
from __future__ import annotations

import json
import math
import re
from typing import Any

from .db import connect

PROVIDER = "BATTERY 연도별 평균 DB"
LEAGUE_CODES = {"KBO": "KBO", "NPB": "NPB", "MLB": "MLB"}


class LeagueAverageError(RuntimeError):
    """선택한 리그·시즌에 사전 등록된 평균이 없을 때 발생한다."""


def _number(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        result = float(str(value).replace(",", "").strip())
    except (TypeError, ValueError):
        return None
    return result if math.isfinite(result) else None


def innings_to_outs(value: Any) -> int | None:
    """야구 이닝 표기 5.2를 17아웃으로 변환한다."""
    if value is None:
        return None
    text = str(value).strip()
    match = re.fullmatch(r"(\d+)(?:\.([0-2]))?", text)
    if not match:
        return None
    return int(match.group(1)) * 3 + int(match.group(2) or 0)


def get_snapshot(league: str, season: int, provider: str = PROVIDER, db_path=None) -> dict[str, Any] | None:
    """선택한 시즌의 타자·투수 평균을 DB에서 읽는다. network access 없음."""
    league_key = str(league or "").strip().upper()
    with connect(db_path) as conn:
        rows = conn.execute(
            """SELECT league, season_year, record_type, metrics_json, source_name,
                      source_url, source_note, team_count, reviewed_at
               FROM league_annual_averages
               WHERE league=? AND season_year=?
               ORDER BY record_type""",
            (league_key, int(season)),
        ).fetchall()
    if not rows:
        return None

    records: dict[str, dict[str, Any]] = {}
    urls: list[str] = []
    source_names: list[str] = []
    team_count = 0
    reviewed_at = None
    for row in rows:
        try:
            metrics = json.loads(row["metrics_json"])
        except (TypeError, json.JSONDecodeError):
            continue
        if not isinstance(metrics, dict):
            continue
        records[str(row["record_type"])] = {
            "metrics": metrics,
            "source_name": str(row["source_name"]),
            "source_url": str(row["source_url"]),
            "source_note": str(row["source_note"] or ""),
            "team_count": int(row["team_count"] or 0),
            "reviewed_at": str(row["reviewed_at"]),
        }
        if row["source_url"] and row["source_url"] not in urls:
            urls.append(str(row["source_url"]))
        if row["source_name"] and row["source_name"] not in source_names:
            source_names.append(str(row["source_name"]))
        team_count = max(team_count, int(row["team_count"] or 0))
        reviewed_at = max(reviewed_at or "", str(row["reviewed_at"] or "")) or None

    if not records:
        return None
    return {
        "provider": provider,
        "producer": " · ".join(source_names),
        "league": league_key,
        "season_year": int(season),
        "records": records,
        "team_count": team_count,
        "teams_with_data": team_count,
        "coverage_complete": True,
        "source_urls": urls,
        "fetched_at": reviewed_at,
        "source_note": "사전 조사한 정규시즌 리그 전체 평균. 앱 실행 중 외부 API를 호출하지 않습니다.",
    }


def snapshot_is_fresh(snapshot: dict[str, Any] | None, max_age_days: int = 0) -> bool:
    """정적 기준 데이터는 API 캐시 만료 개념을 사용하지 않는다."""
    return bool(snapshot and snapshot.get("coverage_complete") and snapshot.get("records"))


def calculate_position_average(
    snapshot: dict[str, Any], record_type: str, position: str | None = None
) -> dict[str, Any]:
    """기존 호출부와 호환하되 포지션을 나누지 않고 리그 전체 평균을 반환한다."""
    record = (snapshot.get("records") or {}).get(str(record_type))
    if not record:
        raise LeagueAverageError("선택한 리그·시즌의 해당 기록 평균이 DB에 등록되어 있지 않습니다.")
    return {
        "provider": snapshot.get("provider", PROVIDER),
        "producer": record.get("source_name"),
        "league": snapshot.get("league"),
        "season_year": int(snapshot.get("season_year")),
        "record_type": str(record_type),
        "position": "리그 전체",
        "sample_players": None,
        "team_count": int(record.get("team_count") or snapshot.get("team_count") or 0),
        "metrics": dict(record.get("metrics") or {}),
        "source_urls": [record.get("source_url")] if record.get("source_url") else [],
        "fetched_at": record.get("reviewed_at"),
        "coverage_complete": True,
        "note": record.get("source_note") or "리그 전체 평균이며 포지션별 평균이 아닙니다.",
    }


def build_player_comparison(player_row: dict[str, Any], average: dict[str, Any]) -> dict[str, Any]:
    """선수 기록과 같은 리그·시즌의 전체 리그 평균을 비교한다."""
    record_type = average["record_type"]
    metric_defs = (
        [
            ("타율", "avg", True, "안타를 만들어 내는 정도", "안타 생산력"),
            ("출루율", "obp", True, "출루하는 정도", "출루 능력"),
            ("장타율", "slg", True, "장타 생산력", "장타 생산력"),
            ("OPS", "ops", True, "전체적인 공격 생산력", "공격 생산력"),
        ] if record_type == "타자" else [
            ("평균자책점", "era", False, "실점 억제 정도", "실점 억제"),
            ("WHIP", "whip", False, "이닝당 출루 허용 정도", "주자 허용"),
            ("9이닝당 탈삼진", "k_per_9", True, "삼진을 잡는 정도", "탈삼진 능력"),
            ("9이닝당 볼넷", "bb_per_9", False, "볼넷 허용 정도", "볼넷 허용"),
        ]
    )
    metrics = []
    for label, key, higher_is_better, explanation, plain_meaning in metric_defs:
        player_value = _number(player_row.get(key))
        average_value = _number(average.get("metrics", {}).get(key))
        if player_value is None or average_value is None:
            continue
        better = player_value > average_value if higher_is_better else player_value < average_value
        close = math.isclose(player_value, average_value, rel_tol=0, abs_tol=0.0005)
        if close:
            comparison = f"{label}이(가) 리그 평균과 비슷합니다."
            better = None
        elif better:
            comparison = f"{plain_meaning}이(가) 리그 평균보다 좋은 편입니다."
        elif higher_is_better:
            comparison = f"{plain_meaning}이(가) 리그 평균보다 낮아 더 살펴볼 필요가 있습니다."
        else:
            comparison = f"{plain_meaning}이(가) 리그 평균보다 높아 더 살펴볼 필요가 있습니다."
        metrics.append({
            "label": label, "key": key, "player_value": player_value,
            "average_value": average_value, "difference": round(player_value - average_value, 4),
            "higher_is_better": higher_is_better, "favorable": better,
            "meaning": explanation, "comparison": comparison,
        })
    if not metrics:
        raise LeagueAverageError("선수 기록과 리그 평균을 비교할 수 있는 공통 항목이 없습니다.")

    favorable = [m for m in metrics if m["favorable"] is True]
    unfavorable = [m for m in metrics if m["favorable"] is False]
    if favorable and len(favorable) > len(unfavorable):
        summary = "리그 평균보다 좋은 기록이 더 많습니다."
    elif unfavorable and len(unfavorable) > len(favorable):
        summary = "리그 평균보다 낮은 기록이 있어 일부 부분을 더 살펴볼 필요가 있습니다."
    else:
        summary = "리그 평균보다 높은 기록과 낮은 기록이 함께 나타납니다."
    return {
        "player_name": player_row.get("player_name") or player_row.get("name") or "선수",
        "league": average.get("league"), "season_year": average.get("season_year"),
        "position": "리그 전체", "record_type": record_type,
        "average_source": average.get("provider"), "producer": average.get("producer"),
        "sample_players": None, "team_count": average.get("team_count"),
        "fetched_at": average.get("fetched_at"), "summary": summary, "metrics": metrics,
        "source_urls": average.get("source_urls", []),
    }


def explain_comparison_without_ai(comparison: dict[str, Any]) -> str:
    """AI 키가 없어도 비교 결과를 쉬운 한국어로 제공한다."""
    lines = [comparison["summary"], ""]
    for item in comparison["metrics"]:
        lines.append(f"- {item['comparison']} (선수 기록 {item['player_value']}, 리그 평균 {item['average_value']})")
    return "\n".join(lines)
