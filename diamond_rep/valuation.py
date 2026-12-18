"""선수 시장 가치 추정 및 계약 비교자료 분석 (v0.7.1).

Python은 등록된 동일 리그·역할·금액 기준의 비교자료 분포를 사용해 연간 금액 참고
범위를 계산한다. 외부 API는 원천 자료를 가져오는 용도이며, AI는 평가 근거와 한계를
설명한다. 실제 출처 확인 자료와 시뮬레이션 자료는 한 평가에서 섞지 않는다.
"""
from __future__ import annotations

import json
import random
from typing import Any

import pandas as pd

from .analytics import innings_to_outs
from . import repository as repo

LEAGUE_CURRENCY = {
    "KBO": "KRW", "NPB": "JPY", "MLB": "USD",
    # 아마추어·독립리그는 실거래 환율 체계가 아닌 가상 데모 계약만 등록한다.
    "아마추어": "KRW", "독립리그": "KRW",
}
ROLE_GROUPS = ["타자", "선발 투수", "구원 투수", "투수(역할 미확인)"]
MIN_COMPARABLES = 3

# 데모값은 통계적 계산과 UI 흐름 확인을 위해 만든 가상 계약 숫자다.
# 실제 리그의 연봉 분포나 계약 사례를 재현한 것이 아니다.
_DEMO_VALUES = {
    ("KBO", "타자"): [350_000_000, 500_000_000, 750_000_000, 1_100_000_000, 1_800_000_000, 2_500_000_000],
    ("KBO", "선발 투수"): [300_000_000, 450_000_000, 700_000_000, 1_000_000_000, 1_500_000_000, 2_100_000_000],
    ("KBO", "구원 투수"): [160_000_000, 220_000_000, 350_000_000, 500_000_000, 750_000_000, 1_000_000_000],
    ("NPB", "타자"): [40_000_000, 75_000_000, 120_000_000, 180_000_000, 300_000_000, 500_000_000],
    ("NPB", "선발 투수"): [35_000_000, 65_000_000, 110_000_000, 180_000_000, 350_000_000, 600_000_000],
    ("NPB", "구원 투수"): [25_000_000, 40_000_000, 75_000_000, 100_000_000, 180_000_000, 300_000_000],
    ("MLB", "타자"): [750_000, 1_500_000, 3_000_000, 6_000_000, 12_000_000, 22_000_000],
    ("MLB", "선발 투수"): [750_000, 1_400_000, 3_000_000, 7_000_000, 14_000_000, 25_000_000],
    ("MLB", "구원 투수"): [650_000, 1_000_000, 2_000_000, 4_000_000, 8_000_000, 14_000_000],
}


def infer_role_group(player: dict[str, Any], record_type: str | None = None) -> str:
    """선수 프로필과 가상 코드에서 가치 비교용 역할을 추정한다."""
    if record_type == "타자":
        return "타자"
    code = str(player.get("synthetic_code") or "")
    career = str(player.get("career") or "")
    if "-SP-" in code or "선발 투수" in career:
        return "선발 투수"
    if "-RP-" in code or "구원 투수" in career:
        return "구원 투수"
    return "투수(역할 미확인)"


def seed_demo_comparables(db_path=None) -> int:
    """리그·역할별 가상 계약 비교자료 54건을 중복 없이 등록한다."""
    rng = random.Random(5055)
    inserted = 0
    for (league, role), amounts in _DEMO_VALUES.items():
        for index, amount in enumerate(amounts, start=1):
            year = [2024, 2024, 2024, 2025, 2025, 2026][index - 1]
            variation = 1 + rng.uniform(-0.035, 0.035)
            annual_value = round(amount * variation)
            data = {
                "dataset_code": f"DEMO-COMP-{league}-{role.replace(' ', '')}-{index:02d}",
                "comparable_label": f"{league} {role} 가상 사례 {index:02d}",
                "league": league,
                "season_year": year,
                "role_group": role,
                "contract_type": "선수-구단 계약(가상)",
                "contract_years": [1, 1, 2, 2, 3, 4][index - 1],
                "annual_value": annual_value,
                "currency": LEAGUE_CURRENCY[league],
                "data_status": "시뮬레이션",
                "source_name": "BATTERY 데모 시뮬레이션 데이터",
                "source_url": None,
                "notes": "실제 선수·구단·계약을 나타내지 않는 가상 비교자료입니다.",
            }
            try:
                repo.add_contract_comparable(data, db_path)
                inserted += 1
            except Exception as exc:
                # 재실행 시 동일 dataset_code 중복만 무시한다. 다른 오류는 숨기지 않는다.
                if "UNIQUE constraint failed" not in str(exc):
                    raise
    return inserted


def _sample_size(row: pd.Series, record_type: str) -> float | None:
    if record_type == "타자":
        value = row.get("plate_appearances")
        try:
            return float(value) if pd.notna(value) else None
        except (TypeError, ValueError):
            return None
    outs = innings_to_outs(row.get("innings_pitched"))
    return outs / 3 if outs is not None else None


def _metric_values(row: pd.Series, record_type: str) -> dict[str, float | None]:
    def number(key: str) -> float | None:
        try:
            value = float(row.get(key))
            return value if pd.notna(value) else None
        except (TypeError, ValueError):
            return None

    if record_type == "타자":
        return {key: number(key) for key in ("ops", "obp", "slg")}
    outs = innings_to_outs(row.get("innings_pitched"))
    innings = outs / 3 if outs else None
    so, bb = number("pitch_strikeouts"), number("pitch_walks")
    return {
        "era": number("era"),
        "whip": number("whip"),
        "k_per_9": so * 9 / innings if innings and so is not None else None,
    }


def _peer_performance_percentile(
    stats: pd.DataFrame,
    target: pd.Series,
    role_group: str,
    min_pa: int,
    min_ip: float,
) -> tuple[float | None, int, dict[str, float]]:
    """동일 출처·리그·시즌·투수 역할의 선수끼리 핵심 지표 백분위를 계산한다."""
    record_type = str(target.get("record_type"))
    league = str(target.get("league") or "")
    season = int(target.get("season_year"))
    source = str(target.get("data_source") or "manual")
    synthetic = int(target.get("is_synthetic") or 0)
    frame = stats.loc[
        (stats["record_type"].astype(str) == record_type)
        & (pd.to_numeric(stats["season_year"], errors="coerce") == season)
        & (stats["league"].fillna("").astype(str) == league)
    ].copy()
    if "data_source" in frame.columns:
        frame = frame.loc[frame["data_source"].fillna("manual").astype(str) == source]
    if "is_synthetic" in frame.columns:
        frame = frame.loc[pd.to_numeric(frame["is_synthetic"], errors="coerce").fillna(0).astype(int) == synthetic]

    if record_type == "투수":
        def role_for_code(value: Any) -> str:
            code = str(value or "")
            if "-SP-" in code:
                return "선발 투수"
            if "-RP-" in code:
                return "구원 투수"
            return "투수(역할 미확인)"
        if "synthetic_code" in frame.columns:
            frame = frame.loc[frame["synthetic_code"].map(role_for_code) == role_group]

    frame["_sample"] = frame.apply(lambda row: _sample_size(row, record_type), axis=1)
    threshold = min_pa if record_type == "타자" else min_ip
    frame = frame.loc[frame["_sample"].fillna(-1) >= threshold].copy()
    if frame.empty:
        return None, 0, {}
    frame = frame.sort_values("_sample", ascending=False, kind="stable")
    frame = frame.drop_duplicates("player_id", keep="first")
    target_player_id = int(target["player_id"])
    peer_frame = frame.loc[frame["player_id"] != target_player_id].copy()
    peer_count = int(peer_frame["player_id"].nunique())
    if peer_count < MIN_COMPARABLES:
        return None, peer_count, {}

    directions = {"ops": "higher", "obp": "higher", "slg": "higher"} if record_type == "타자" else {
        "era": "lower", "whip": "lower", "k_per_9": "higher"
    }
    target_values = _metric_values(target, record_type)
    percentiles: dict[str, float] = {}
    for metric, direction in directions.items():
        values = peer_frame.apply(lambda row: _metric_values(row, record_type).get(metric), axis=1)
        values = pd.to_numeric(values, errors="coerce")
        if values.notna().sum() < MIN_COMPARABLES or target_values.get(metric) is None:
            continue
        combined = pd.concat([values.reset_index(drop=True), pd.Series([target_values[metric]])], ignore_index=True)
        ranks = combined.rank(method="average", ascending=(direction == "higher"), pct=True)
        # lower-is-better 지표는 값이 낮은 선수가 높은 백분위를 받도록 순위를 뒤집는다.
        if direction == "lower":
            ranks = combined.rank(method="average", ascending=False, pct=True)
        percentiles[metric] = float(ranks.iloc[-1] * 100)

    if len(percentiles) < 2:
        return None, peer_count, percentiles
    return float(sum(percentiles.values()) / len(percentiles)), peer_count, percentiles


def _round_currency(value: float, currency: str) -> float:
    unit = {"KRW": 1_000_000, "JPY": 100_000, "USD": 10_000}.get(currency, 1)
    return float(round(value / unit) * unit)


def estimate_player_value(
    stats: pd.DataFrame,
    player: dict[str, Any],
    stat_id: int,
    comparables: pd.DataFrame,
    *,
    min_pa: int = 100,
    min_ip: float = 30,
    min_comparables: int = MIN_COMPARABLES,
    evidence_mode: str = "자동",
    amount_basis: str = "자동",
) -> dict[str, Any]:
    """동일 리그·역할·통화의 비교 계약을 기반으로 연간 계약 참고 범위를 산출한다.

    실제 출처 확인 자료와 시뮬레이션 자료는 절대 한 평가에서 섞지 않는다.
    자동 모드는 해당 범위에 출처 확인 자료가 하나라도 있으면 그 자료만 사용하고,
    전혀 없을 때에만 시뮬레이션 자료를 선택한다.
    """
    if stats is None or stats.empty:
        raise ValueError("선수 시즌 기록이 없습니다.")
    matches = stats.loc[pd.to_numeric(stats["stat_id"], errors="coerce") == int(stat_id)]
    if matches.empty:
        raise ValueError("선택한 시즌 기록을 찾을 수 없습니다.")
    target = matches.iloc[0]
    record_type = str(target.get("record_type"))
    league = str(target.get("league") or "")
    season_year = int(target.get("season_year"))
    role_group = infer_role_group(player, record_type)
    target_is_synthetic = bool(int(target.get("is_synthetic") or 0))
    currency = LEAGUE_CURRENCY.get(league)
    if currency is None:
        raise ValueError("현재 가치평가에 사용할 계약 비교자료와 통화 기준이 없습니다.")

    sample = _sample_size(target, record_type)
    minimum = min_pa if record_type == "타자" else min_ip
    if sample is None or sample < minimum:
        unit = "PA" if record_type == "타자" else "IP"
        raise ValueError(f"최소 표본 기준({minimum} {unit})에 미달하여 평가를 보류합니다.")

    if comparables is None or comparables.empty:
        raise ValueError("등록된 계약 비교자료가 없습니다.")
    candidates = comparables.loc[
        (comparables["league"].astype(str) == league)
        & (comparables["role_group"].astype(str) == role_group)
        & (comparables["currency"].astype(str) == currency)
        & (pd.to_numeric(comparables["season_year"], errors="coerce") <= season_year)
        & (pd.to_numeric(comparables["season_year"], errors="coerce") >= season_year - 2)
        & (comparables["data_status"].isin(["시뮬레이션", "출처 확인"]))
    ].copy()
    candidates["annual_value"] = pd.to_numeric(candidates["annual_value"], errors="coerce")
    candidates = candidates.loc[candidates["annual_value"].gt(0)].copy()
    verified = candidates.loc[candidates["data_status"] == "출처 확인"].copy()
    simulated = candidates.loc[candidates["data_status"] == "시뮬레이션"].copy()
    if evidence_mode == "자동":
        selected_mode = "출처 확인 자료" if not verified.empty else "가상 시연 자료"
    elif evidence_mode in {"출처 확인 자료", "가상 시연 자료"}:
        selected_mode = evidence_mode
    else:
        raise ValueError("가치평가 자료 유형은 자동, 출처 확인 자료, 가상 시연 자료 중 하나여야 합니다.")
    usable = verified if selected_mode == "출처 확인 자료" else simulated
    if "amount_basis" not in usable.columns:
        usable = usable.copy()
        usable["amount_basis"] = "연간 기본 연봉"
    else:
        usable = usable.copy()
        usable["amount_basis"] = usable["amount_basis"].fillna("연간 기본 연봉").astype(str)

    # 서로 다른 금액 기준(기본 연봉·연평균 계약금액·보도 추정치)을 한 분포에
    # 섞으면 비교가 왜곡될 수 있으므로 한 번의 평가에는 하나의 기준만 사용한다.
    if amount_basis == "자동":
        basis_counts = usable["amount_basis"].value_counts().to_dict()
        basis_priority = {
            "연간 기본 연봉": 0, "연평균 계약금액": 1, "보도 추정 연봉": 2,
        }
        selected_basis = sorted(
            basis_counts,
            key=lambda value: (-int(basis_counts[value]), basis_priority.get(str(value), 99), str(value)),
        )[0] if basis_counts else "연간 기본 연봉"
    else:
        selected_basis = str(amount_basis)
        if selected_basis not in set(usable["amount_basis"].astype(str)):
            available = ", ".join(sorted(set(usable["amount_basis"].astype(str)))) or "없음"
            raise ValueError(f"선택한 금액 기준의 비교자료가 없습니다. 사용 가능한 기준: {available}")
    usable = usable.loc[usable["amount_basis"] == selected_basis].copy()

    if selected_mode == "출처 확인 자료" and target_is_synthetic:
        raise ValueError(
            "선택한 선수의 성적이 가상 데이터입니다. 실제 계약자료를 사용한 실제 가치평가는 "
            "실제 선수 성적 자료가 준비된 뒤 진행하세요. 가상 선수는 가상 시연자료로만 평가할 수 있습니다."
        )
    if len(usable) < int(min_comparables):
        label = "출처 확인 자료" if selected_mode == "출처 확인 자료" else "가상 시연 자료"
        raise ValueError(
            f"{label} 중 동일 리그·역할·금액 기준({selected_basis})의 최근 3시즌 비교자료가 "
            f"{len(usable)}건입니다. 최소 {int(min_comparables)}건이 필요합니다. "
            "서로 다른 금액 기준이나 실제·가상 자료를 섞지 않습니다."
        )

    usable = usable.sort_values(["season_year", "comparable_id"], ascending=[False, False], kind="stable")
    values = usable["annual_value"]
    q25, median, q75 = (float(values.quantile(q)) for q in (0.25, 0.50, 0.75))

    performance, peer_count, metric_percentiles = _peer_performance_percentile(
        stats, target, role_group, min_pa, min_ip
    )
    # 시연용 투명 규칙: 성적 백분위 50을 1.00배로 두고, 0~100에 따라 0.80~1.20배.
    # 이는 검증된 시장 가격 모델이 아닌 포트폴리오용 민감도 가정이다.
    multiplier = 1.0 if performance is None else max(0.80, min(1.20, 0.80 + performance * 0.004))
    low = _round_currency(q25 * multiplier, currency)
    base = _round_currency(median * multiplier, currency)
    high = _round_currency(q75 * multiplier, currency)

    all_synthetic = selected_mode == "가상 시연 자료"
    dispersion = (q75 - q25) / median if median else 1.0
    if all_synthetic:
        confidence = "시뮬레이션 전용"
        evidence = "가상 계약 비교자료 기반"
    else:
        if len(usable) >= 8 and dispersion <= 0.35:
            confidence = "높음"
        elif len(usable) >= 5 and dispersion <= 0.60:
            confidence = "보통"
        else:
            confidence = "낮음"
        source_types = set(usable.get("source_type", pd.Series(dtype=str)).fillna("수동 등록").astype(str))
        evidence = "출처 확인 계약자료 기반" if len(source_types) == 1 else "여러 출처의 확인 자료 기반"

    notes = [
        f"비교 집단: {league} {role_group}, {season_year - 2}~{season_year} 계약 시즌, {len(usable)}건.",
        "연간 계약금액의 25% 지점·중간값·75% 지점을 기준으로 하한·기준·상한을 산출했습니다.",
        f"자료 선택 방식: {selected_mode}. 실제 출처 확인 자료와 가상 시연 자료는 한 계산에서 섞지 않습니다.",
        f"금액 기준: {selected_basis}. 서로 다른 금액 기준은 한 계산에서 섞지 않습니다.",
        f"성적 조정계수: 0.80 + (성적 백분위 × 0.004) = {multiplier:.3f}배. 성적 비교가 불가능하면 1.000배를 적용합니다.",
        "성적 백분위는 동일 리그·시즌·데이터 출처·가상/일반 구분 및 동일 역할의 비교 선수 기록으로 계산합니다.",
        "이 결과는 연간 계약금액의 참고용 추정이며, 실제 시장가치·구단 제안액·보장 계약액을 의미하지 않습니다.",
        "선수 나이, FA/서비스타임 자격, 세부 포지션, 수비 기여, 부상 이력, 계약 옵션·인센티브, 외국인 선수 규정 및 구단별 예산은 아직 반영하지 않습니다.",
        "신뢰도 표시는 비교자료 개수와 금액 분산을 이용한 참고 등급이며, 통계적 신뢰구간이나 실제 계약 성사 가능성이 아닙니다.",
    ]
    if performance is None:
        notes.append(f"성적 백분위 계산에 필요한 동일 역할 비교 선수가 부족합니다(비교 선수 {peer_count}명). 계약 비교자료 중앙값에 성적 조정 없이 산출했습니다.")
    if all_synthetic:
        notes.append("사용된 계약 비교자료가 모두 가상 데모 데이터입니다. 실제 연봉 협상 근거로 사용하면 안 됩니다.")

    return {
        "player_id": int(player["player_id"]),
        "player_name": str(player.get("name") or target.get("player_name") or "선수"),
        "stat_id": int(stat_id),
        "league": league,
        "season_year": season_year,
        "record_type": record_type,
        "role_group": role_group,
        "currency": currency,
        "estimate_low": low,
        "estimate_base": base,
        "estimate_high": high,
        "comparable_count": int(len(usable)),
        "evidence_mode": selected_mode,
        "requested_evidence_mode": evidence_mode,
        "amount_basis": selected_basis,
        "requested_amount_basis": amount_basis,
        "performance_percentile": performance,
        "performance_metrics": metric_percentiles,
        "target_metrics": _metric_values(target, record_type),
        "data_source": str(target.get("data_source") or "manual"),
        "is_synthetic": target_is_synthetic,
        "sample_size": sample,
        "peer_count": peer_count,
        "confidence_label": confidence,
        "evidence_label": evidence,
        "multiplier": multiplier,
        "comparable_ids": [int(x) for x in usable["comparable_id"].tolist()],
        "comparables": usable.reset_index(drop=True),
        "method_notes": "\n".join(f"- {note}" for note in notes),
        "notes": notes,
    }


def format_money(value: float, currency: str) -> str:
    """리그별 통화 단위를 알아보기 쉽게 표시한다."""
    if currency == "KRW":
        return f"₩{value / 100_000_000:,.1f}억"
    if currency == "JPY":
        return f"¥{value / 100_000_000:,.2f}억"
    if currency == "USD":
        return f"${value / 1_000_000:,.2f}M"
    return f"{value:,.0f} {currency}"


def valuation_to_repository_payload(report: dict[str, Any]) -> dict[str, Any]:
    return {
        "player_id": report["player_id"],
        "stat_id": report["stat_id"],
        "league": report["league"],
        "season_year": report["season_year"],
        "record_type": report["record_type"],
        "role_group": report["role_group"],
        "estimate_low": report["estimate_low"],
        "estimate_base": report["estimate_base"],
        "estimate_high": report["estimate_high"],
        "currency": report["currency"],
        "comparable_count": report["comparable_count"],
        "performance_percentile": report["performance_percentile"],
        "confidence_label": report["confidence_label"],
        "evidence_label": report["evidence_label"],
        "method_version": "v0.7.1",
        "method_notes": report["method_notes"],
        "comparable_ids_json": json.dumps(report["comparable_ids"], ensure_ascii=False),
        "comparables_snapshot_json": json.dumps(
            report["comparables"][ [
                "comparable_id", "comparable_label", "league", "season_year", "role_group",
                "contract_years", "annual_value", "currency", "data_status", "source_name", "source_url",
                "player_name", "team_name", "source_type", "amount_basis", "external_id", "source_retrieved_at",
                "reference_player_id", "reference_stat_id", "reference_player_name",
            ] ].where(pd.notna(report["comparables"]), None).to_dict(orient="records"),
            ensure_ascii=False,
        ),
    }
