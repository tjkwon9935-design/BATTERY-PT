"""선수 강점·약점 분석 (v0.5.1).

같은 리그·시즌·기록 유형의 등록 선수 데이터를 비교하는 규칙 기반 분석이다.
외부 기준값이나 AI가 없는 값을 만들어내지 않는다. 비교 선수 수와 시즌 표본이
충분하지 않으면 강점/보완점 판정을 보류하고, 데이터 부족을 명시한다.
"""
from __future__ import annotations

from typing import Any

import pandas as pd

from .analytics import innings_to_outs

MIN_PEERS_DEFAULT = 3
MIN_PA_DEFAULT = 100
MIN_IP_DEFAULT = 30

_BATTING_METRICS = [
    ("OPS", "ops", "higher", "출루율과 장타율을 합산한 공격 생산성 지표"),
    ("출루율 (OBP)", "obp", "higher", "타석에서 출루하는 비율을 나타냅니다."),
    ("장타율 (SLG)", "slg", "higher", "타수당 루타 생산 수준을 나타냅니다."),
    ("타율 (AVG)", "avg", "higher", "타수 대비 안타 비율을 나타냅니다."),
    ("볼넷 비율 (BB%)", "bb_pct", "higher", "타석 대비 볼넷 비율입니다."),
    ("삼진 비율 (K%)", "k_pct", "lower", "타석 대비 삼진 비율입니다. 낮을수록 유리하게 해석합니다."),
    ("타석당 홈런 (HR/600PA)", "hr_per_600_pa", "higher", "600타석 기준으로 환산한 홈런 생산 빈도입니다."),
]

_PITCHING_METRICS = [
    ("평균자책점 (ERA)", "era", "lower", "9이닝당 자책점입니다. 낮을수록 유리합니다."),
    ("이닝당 출루 허용 (WHIP)", "whip", "lower", "이닝당 허용한 안타와 볼넷의 합입니다. 낮을수록 유리합니다."),
    ("9이닝당 탈삼진 (K/9)", "k_per_9", "higher", "9이닝 기준 탈삼진 수입니다."),
    ("9이닝당 볼넷 (BB/9)", "bb_per_9", "lower", "9이닝 기준 볼넷 수입니다. 낮을수록 유리합니다."),
    ("탈삼진/볼넷 (K/BB)", "k_bb_ratio", "higher", "볼넷 1개당 탈삼진 수입니다."),
]


def _number(value: Any) -> float | None:
    if value is None or pd.isna(value) or str(value).strip() == "":
        return None
    try:
        result = float(value)
    except (TypeError, ValueError):
        return None
    return result if pd.notna(result) else None


def _metric_values(row: pd.Series, record_type: str) -> dict[str, float | None]:
    if record_type == "타자":
        pa = _number(row.get("plate_appearances"))
        walks = _number(row.get("walks"))
        strikeouts = _number(row.get("strikeouts"))
        home_runs = _number(row.get("home_runs"))
        return {
            "ops": _number(row.get("ops")),
            "obp": _number(row.get("obp")),
            "slg": _number(row.get("slg")),
            "avg": _number(row.get("avg")),
            "bb_pct": (walks / pa) if pa and walks is not None else None,
            "k_pct": (strikeouts / pa) if pa and strikeouts is not None else None,
            "hr_per_600_pa": (home_runs / pa * 600) if pa and home_runs is not None else None,
        }

    outs = innings_to_outs(row.get("innings_pitched"))
    innings = outs / 3 if outs is not None and outs > 0 else None
    strikeouts = _number(row.get("pitch_strikeouts"))
    walks = _number(row.get("pitch_walks"))
    return {
        "era": _number(row.get("era")),
        "whip": _number(row.get("whip")),
        "k_per_9": (strikeouts * 9 / innings) if innings and strikeouts is not None else None,
        "bb_per_9": (walks * 9 / innings) if innings and walks is not None else None,
        "k_bb_ratio": (strikeouts / walks) if walks and strikeouts is not None else None,
    }


def _sample_size(row: pd.Series, record_type: str) -> tuple[float | None, str]:
    if record_type == "타자":
        return _number(row.get("plate_appearances")), "타석(PA)"
    outs = innings_to_outs(row.get("innings_pitched"))
    return ((outs / 3) if outs is not None else None), "이닝(IP)"


def _choose_one_record_per_player(frame: pd.DataFrame, record_type: str) -> pd.DataFrame:
    """팀별 분할 기록이 중복되면 표본 규모가 가장 큰 행 하나만 비교에 사용한다.

    현재 스키마에는 팀별 분할을 공식 합산하기 위한 모든 원시 이벤트 항목이
    저장되어 있지 않으므로, 불완전한 합산 대신 사용 행을 명확히 제한한다.
    """
    if frame.empty:
        return frame.copy()
    result = frame.copy()
    sample = result.apply(lambda row: _sample_size(row, record_type)[0] or -1, axis=1)
    result["_sample_size"] = sample
    result = result.sort_values(["_sample_size", "stat_id"], ascending=[False, False], kind="stable")
    result = result.drop_duplicates(subset=["player_id"], keep="first")
    return result.drop(columns=["_sample_size"]).reset_index(drop=True)


def _format_value(metric_key: str, value: float | None) -> str:
    if value is None:
        return "자료 없음"
    if metric_key in {"ops"}:
        return f"{value:.3f}"
    if metric_key in {"obp", "slg", "avg", "bb_pct", "k_pct"}:
        return f"{value:.3f}" if metric_key in {"obp", "slg", "avg"} else f"{value * 100:.1f}%"
    if metric_key in {"era", "whip", "k_bb_ratio"}:
        return f"{value:.2f}"
    if metric_key in {"k_per_9", "bb_per_9"}:
        return f"{value:.2f}"
    if metric_key == "hr_per_600_pa":
        return f"{value:.1f}"
    return f"{value:,.2f}"


def _interpret_relative_position(
    label: str,
    classification: str,
    direction: str,
    value_display: str,
    peer_median_display: str,
    peer_count: int,
    percentile_display: str,
    value: float | None,
    peer_median: float | None,
) -> str:
    """비교 결과를 전문용어를 줄인 짧고 쉬운 문장으로 바꾼다."""
    if classification in {"표본 부족", "자료 부족"}:
        return "선수 기록이나 비교 선수 기록이 부족해 아직 판단하기 어렵습니다."

    if classification == "상대적 강점":
        if direction == "higher":
            comparison = f"비교 선수들의 중간값({peer_median_display})보다 높습니다"
        else:
            comparison = (
                f"낮을수록 좋은 지표이며, 비교 선수들의 중간값({peer_median_display})보다 낮습니다"
            )
        return (
            f"{label} 기록은 {value_display}입니다. {comparison}. "
            f"비교 선수 {peer_count}명과 함께 비교했을 때 상위 25% 안에 들어 강점으로 볼 수 있습니다."
        )

    if classification == "추가 확인 영역":
        if direction == "higher":
            comparison = f"비교 선수들의 중간값({peer_median_display})보다 낮습니다"
        else:
            comparison = (
                f"낮을수록 좋은 지표인데, 비교 선수들의 중간값({peer_median_display})보다 높습니다"
            )
        return (
            f"{label} 기록은 {value_display}입니다. {comparison}. "
            f"비교 선수 {peer_count}명과 함께 비교했을 때 하위 25%에 해당해, 최근 기록과 함께 더 살펴볼 필요가 있습니다."
        )

    if classification == "중간 범위":
        if peer_median_display == "자료 없음":
            return "비교할 기록이 부족해 자세한 결과를 보여주기 어렵습니다."
        if value is None or peer_median is None:
            relation = "비교 선수들과 어느 정도 차이가 있는지 판단하기 어렵습니다"
        elif value > peer_median:
            relation = "비교 선수들의 중간값보다 높습니다"
        elif value < peer_median:
            relation = "비교 선수들의 중간값보다 낮습니다"
        else:
            relation = "비교 선수들의 중간값과 같습니다"
        advantage_note = "이 지표는 낮을수록 좋습니다. " if direction == "lower" else ""
        return (
            f"{label} 기록은 {value_display}입니다. {advantage_note}{relation}. "
            "비교 선수들 가운데 상위 25%나 하위 25%에는 들지 않아 중간 수준입니다."
        )

    return "현재 등록된 기록만으로는 이 항목을 판단하기 어렵습니다."


def _classification_display(classification: str) -> str:
    """내부 판정 이름을 화면에 보여줄 쉬운 표현으로 바꾼다."""
    return {
        "상대적 강점": "강점",
        "추가 확인 영역": "더 살펴볼 부분",
        "중간 범위": "중간 수준",
        "표본 부족": "기록 부족",
        "자료 부족": "자료 부족",
    }.get(classification, "판정 보류")


def analyze_player_performance(
    stats: pd.DataFrame,
    stat_id: int,
    *,
    min_peers: int = MIN_PEERS_DEFAULT,
    min_pa: int = MIN_PA_DEFAULT,
    min_ip: float = MIN_IP_DEFAULT,
) -> dict[str, Any]:
    """선수 한 시즌을 같은 리그·시즌의 등록 선수 집단과 비교한다.

    strength / area_to_review는 비교 집단 내 백분위로만 결정한다.
    상위 25% 초과 경계는 상대적 강점, 하위 25% 미만 경계는 추가 확인 영역, 나머지는 중간 범위다.
    """
    if stats is None or stats.empty:
        raise ValueError("분석할 시즌 기록이 없습니다.")
    if int(min_peers) < 1:
        raise ValueError("비교 선수 수는 1명 이상이어야 합니다.")
    if "stat_id" not in stats.columns:
        raise ValueError("시즌 기록에 stat_id가 없습니다.")

    target_rows = stats.loc[pd.to_numeric(stats["stat_id"], errors="coerce") == int(stat_id)]
    if target_rows.empty:
        raise ValueError("선택한 시즌 기록을 찾을 수 없습니다.")
    target = target_rows.iloc[0].copy()
    record_type = str(target.get("record_type") or "")
    if record_type not in {"타자", "투수"}:
        raise ValueError("타자 또는 투수 기록만 분석할 수 있습니다.")

    season_year = int(target["season_year"])
    league = str(target.get("league") or "")
    player_id = int(target["player_id"])
    comparison = stats.loc[
        (stats["record_type"] == record_type)
        & (pd.to_numeric(stats["season_year"], errors="coerce") == season_year)
        & (stats["league"].fillna("").astype(str) == league)
    ].copy()
    # 데이터 유형과 출처를 모두 일치시켜 서로 다른 비교 집단이 섞이지 않게 한다.
    if "is_synthetic" in comparison.columns:
        target_is_synthetic = bool(target.get("is_synthetic", 0))
        comparison = comparison.loc[
            pd.to_numeric(comparison["is_synthetic"], errors="coerce").fillna(0).astype(int)
            == int(target_is_synthetic)
        ].copy()
    target_source = target.get("data_source")
    if "data_source" in comparison.columns and target_source is not None and not pd.isna(target_source):
        comparison = comparison.loc[
            comparison["data_source"].fillna("manual").astype(str) == str(target_source)
        ].copy()

    collapsed = _choose_one_record_per_player(comparison, record_type)
    target_values = _metric_values(target, record_type)
    target_sample, sample_label = _sample_size(target, record_type)
    required_sample = float(min_pa if record_type == "타자" else min_ip)
    sample_ok = target_sample is not None and target_sample >= required_sample

    peer_rows = collapsed.loc[pd.to_numeric(collapsed["player_id"], errors="coerce") != player_id].copy()
    peer_samples = peer_rows.apply(lambda row: _sample_size(row, record_type)[0], axis=1)
    peer_rows = peer_rows.loc[peer_samples.fillna(-1) >= required_sample].copy()
    peer_count = int(peer_rows["player_id"].nunique()) if not peer_rows.empty else 0

    metric_defs = _BATTING_METRICS if record_type == "타자" else _PITCHING_METRICS
    metrics: list[dict[str, Any]] = []
    strengths: list[dict[str, Any]] = []
    areas_to_review: list[dict[str, Any]] = []
    neutral: list[dict[str, Any]] = []

    for label, key, direction, explanation in metric_defs:
        value = target_values.get(key)
        peer_values = []
        for _, peer in peer_rows.iterrows():
            peer_value = _metric_values(peer, record_type).get(key)
            if peer_value is not None:
                peer_values.append(float(peer_value))

        classification = "자료 부족"
        percentile = None
        peer_median = float(pd.Series(peer_values).median()) if peer_values else None
        metric_peer_count = len(peer_values)
        if value is not None and sample_ok and metric_peer_count >= int(min_peers):
            combined = pd.Series(peer_values + [float(value)], dtype="float64")
            ascending = direction == "higher"
            rank = float(combined.rank(method="average", ascending=ascending).iloc[-1])
            # 0~100 백분위의 중앙 순위(mid-rank percentile). 표본이 작아도
            # 최상·최하 관측값이 각각 분포의 바깥쪽 위치에 놓이도록 한다.
            percentile = ((rank - 0.5) / len(combined)) * 100
            if percentile >= 75:
                classification = "상대적 강점"
            elif percentile <= 25:
                classification = "추가 확인 영역"
            else:
                classification = "중간 범위"
        elif value is not None and not sample_ok:
            classification = "표본 부족"

        value_display = _format_value(key, value)
        peer_median_display = _format_value(key, peer_median)
        percentile_display = f"{percentile:.0f}%" if percentile is not None else "-"
        interpretation = _interpret_relative_position(
            label, classification, direction, value_display, peer_median_display,
            metric_peer_count, percentile_display, value, peer_median,
        )
        item = {
            "label": label,
            "key": key,
            "value": value,
            "value_display": value_display,
            "direction": direction,
            "explanation": explanation,
            "peer_median": peer_median,
            "peer_median_display": peer_median_display,
            "peer_count": metric_peer_count,
            "percentile": percentile,
            "percentile_display": percentile_display,
            "classification": classification,
            "classification_display": _classification_display(classification),
            "interpretation": interpretation,
        }
        metrics.append(item)
        if classification == "상대적 강점":
            strengths.append(item)
        elif classification == "추가 확인 영역":
            areas_to_review.append(item)
        elif classification == "중간 범위":
            neutral.append(item)

    duplicate_player_rows = int(comparison["player_id"].duplicated().sum()) if not comparison.empty else 0
    notes = [
        f"{league or '리그 미입력'} {season_year}시즌의 {record_type} 선수끼리 비교했습니다.",
        f"판정에 필요한 최소 기록은 {'타석 ' + str(int(required_sample)) + ' 이상' if record_type == '타자' else '투구 이닝 ' + str(required_sample) + ' 이상'}입니다.",
        "강점과 더 살펴볼 부분은 BATTERY에 등록된 같은 조건의 선수들과 비교해 정합니다. 리그 전체 평균이나 공식 선수 평가를 뜻하지는 않습니다.",
    ]
    if duplicate_player_rows:
        notes.append("같은 선수가 한 시즌에 여러 구단에서 뛴 경우, 구단별 기록을 모두 합치지 않고 가장 많은 기록이 있는 한 구단의 기록만 비교했습니다.")
    if peer_count < int(min_peers):
        notes.append(f"비교 선수는 {peer_count}명입니다. 강점과 더 살펴볼 부분을 나누려면 최소 {int(min_peers)}명이 필요합니다.")
    if not sample_ok:
        notes.append("선택한 선수의 시즌 기록이 기준보다 적어 강점·보완점 판단을 보류했습니다.")
    if int(min_peers) < 3:
        notes.append("비교 선수 1~2명만 사용한 분석입니다. 비교 인원이 적어 결과가 달라질 수 있으니 참고용으로만 봐 주세요.")
    if not strengths and not areas_to_review and peer_count >= int(min_peers) and sample_ok:
        notes.append("선택한 지표 중 뚜렷한 강점이나 더 살펴볼 부분으로 나온 항목이 없습니다.")

    source_value = target.get("data_source")
    source = "manual" if source_value is None or pd.isna(source_value) or str(source_value).strip() == "" else str(source_value)
    source_label = {
        "mlb_stats_api": "이전 버전 외부 기록(읽기 전용)",
        "legacy_external": "이전 버전 외부 기록(읽기 전용)",
        "demo_seed_v052": "기본 데모 데이터",
    }.get(source, "기본 데모 데이터" if bool(target.get("is_synthetic", 0)) else "수동 입력")
    team_value = target.get("team")
    team = "" if team_value is None or pd.isna(team_value) else str(team_value)
    innings_value = target.get("innings_pitched")
    innings_display = "자료 없음" if innings_value is None or pd.isna(innings_value) or str(innings_value).strip() == "" else str(innings_value)

    return {
        "stat_id": int(stat_id),
        "player_id": player_id,
        "player_name": str(target.get("player_name") or "이름 미확인"),
        "record_type": record_type,
        "season_year": season_year,
        "league": league,
        "team": team,
        "sample_size": target_sample,
        "sample_size_display": (innings_display if record_type == "투수" else (f"{int(target_sample):,}" if target_sample is not None else "자료 없음")),
        "sample_label": sample_label,
        "required_sample": required_sample,
        "sample_ok": bool(sample_ok),
        "peer_count": peer_count,
        "min_peers": int(min_peers),
        "can_classify": bool(sample_ok and peer_count >= int(min_peers)),
        "source": source,
        "source_label": source_label,
        "is_synthetic": bool(target.get("is_synthetic", 0)) if not pd.isna(target.get("is_synthetic", 0)) else False,
        "metrics": metrics,
        "strengths": strengths,
        "areas_to_review": areas_to_review,
        "neutral": neutral,
        "notes": notes,
    }


def report_to_markdown(report: dict[str, Any]) -> str:
    """분석 내용을 Markdown 보고서로 변환한다."""
    lines = [
        f"# 선수 성적 분석 보고서 — {report['player_name']}",
        "",
        f"- 구분: {report['record_type']}",
        f"- 시즌 / 리그: {report['season_year']} / {report['league']}",
        f"- 구단: {report['team'] or '미입력'}",
        f"- 데이터 출처: {report['source_label']}",
        f"- 데이터 유형: {'가상 합성 데이터' if report.get('is_synthetic') else '실제/수동 관리 데이터'}",
        f"- 비교 대상: 같은 리그·시즌에 기록이 있는 선수 {report['peer_count']}명",
        f"- 표본: {report['sample_size_display']} {report['sample_label']}",
        "",
        "## 지표별 비교",
        "| 지표 | 선수 기록 | 비교 선수 중간값 | 비교 위치 | 결과 |",
        "|---|---:|---:|---:|---|",
    ]
    for item in report["metrics"]:
        lines.append(
            f"| {item['label']} | {item['value_display']} | {item['peer_median_display']} | "
            f"{item['percentile_display']} | {item['classification_display']} |"
        )
    lines.extend(["", "## 강점"])
    if report["strengths"]:
        lines.extend(
            f"- **{x['label']} ({x['value_display']})**: {x['interpretation']}"
            for x in report["strengths"]
        )
    else:
        lines.append("- 현재 기록만으로는 해당 항목을 찾지 못했습니다.")
    lines.extend(["", "## 더 살펴볼 부분"])
    if report["areas_to_review"]:
        lines.extend(
            f"- **{x['label']} ({x['value_display']})**: {x['interpretation']}"
            for x in report["areas_to_review"]
        )
    else:
        lines.append("- 현재 기록만으로는 해당 항목을 찾지 못했습니다.")
    lines.extend(["", "## 분석 유의사항"])
    lines.extend(f"- {note}" for note in report["notes"])
    lines.append("- 본 보고서는 등록된 통계의 상대적 비교이며, 전문가 평가나 선수 가치·계약 판단을 대체하지 않습니다.")
    if report.get("is_synthetic"):
        lines.append("- 이 선수와 시즌 기록은 분석·시연을 위해 생성한 가상 합성 데이터이며 실제 선수·구단·경기 기록이 아닙니다.")
    return "\n".join(lines) + "\n"
