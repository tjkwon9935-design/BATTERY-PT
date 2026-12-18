"""근거 기반 AI 선수·계약 협상 보고서 생성 (v0.6.1.1).

통계·시즌 추세·강점/보완점·연봉 참고 범위는 기존 Python 분석 모듈이 계산한다.
Gemini/Groq는 전달받은 구조화 근거를 한국어 문서로 서술하는 역할만 수행한다.
API 키는 인자로만 전달하며 파일이나 DB에 저장하지 않는다.
"""
from __future__ import annotations

import json
import os
import random
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any

import pandas as pd

from . import intelligence, trends, valuation
from .demo_mode import AI_DISABLED_MESSAGE, ai_enabled

# 모델 ID는 앱이 관리한다. 사용자가 모델명을 입력할 필요가 없으며,
# 일시 장애·혼잡·모델 사용 불가 시 같은 제공자의 다음 후보로 자동 전환한다.
MODEL_CASCADES = {
    "Gemini": (
        "gemini-3.5-flash-lite",
        "gemini-3.6-flash",
        "gemini-3.1-flash-lite",
    ),
    "Groq": (
        "openai/gpt-oss-20b",
        "openai/gpt-oss-120b",
    ),
}
DEFAULT_MODELS = {provider: models[0] for provider, models in MODEL_CASCADES.items()}


@dataclass(frozen=True)
class ReportGenerationResult:
    """보고서 본문과 실제 사용한 모델·자동 전환 이력."""

    text: str
    model: str
    attempted_models: tuple[str, ...]

    @property
    def fallback_used(self) -> bool:
        return bool(self.attempted_models and self.model != self.attempted_models[0])

SYSTEM_INSTRUCTIONS = """당신은 야구 기록을 일반인도 바로 이해할 수 있게 정리하는 분석 보조자다.
보고서는 길거나 전문적으로 보이는 문서가 아니라, 담당자가 핵심을 빠르게 파악하는 짧은 실무 메모여야 한다.
반드시 지킬 규칙:
1. 전달된 JSON에 있는 사실과 수치만 사용한다. 숫자, 성적, 계약금액, 기록·날짜·선수 이력을 만들거나 추측하지 않는다.
2. Python이 계산한 값은 그대로 사용한다. AI가 수치를 재계산하거나 평가 결과를 바꾸지 않는다.
3. 어려운 야구 용어는 쉬운 말로 바꾸고, 꼭 필요한 경우에만 짧게 뜻을 덧붙인다.
4. 숫자를 나열하지 말고 그 숫자가 의미하는 점을 한 문장으로 설명한다.
5. 강점·약점·상승세·하락세는 실제로 제공된 비교 결과와 시즌 기록이 있을 때만 언급한다.
6. 자료가 없거나 부족한 항목은 억지로 채우지 말고 '자료 부족으로 판단 보류'라고 짧게 쓴다. 부족한 자료를 추측으로 메우지 않는다.
7. 가상·시뮬레이션 자료는 반드시 가상 자료라고 표시하고 실제 기록이나 계약 사례처럼 표현하지 않는다.
8. 서론, 인사말, 장황한 결론, 일반적인 야구 상식, 반복되는 주의 문구, 근거 없는 격려·홍보 문구를 쓰지 않는다.
9. 지정된 제목 외의 추가 제목이나 별도 부록을 만들지 않는다. 각 항목은 최대 1~2문장 또는 2개 bullet로 제한한다.
10. 이 글은 AI가 근거 자료를 정리한 의견 초안이다. DB에 기록된 사실처럼 단정하지 말고, 최종 판단은 담당자가 한다는 전제로 쓴다.
"""

REPORT_TEMPLATE = """아래 근거 자료로 담당자가 빠르게 읽을 수 있는 간결한 선수 분석 보고서를 작성하라.

아래 다섯 항목만, 반드시 이 순서로 작성한다.
# 선수 분석 보고서
## 종합 평가
## 주요 강점
## 더 살펴볼 점
## 최근 경기력 변화
## 에이전시 의견

작성 규칙:
- 전체 분량은 짧은 문장 8~12개 이내로 제한한다. 인사말·서론·마무리 인사·별도 주의사항 목록은 쓰지 않는다.
- '종합 평가'는 현재 상태를 1~2문장으로 요약한다.
- '주요 강점'과 '더 살펴볼 점'은 근거가 확인되는 내용만 최대 2개씩 bullet로 쓴다. 근거가 없으면 '확인된 항목 없음'이라고 한 줄만 쓴다.
- '최근 경기력 변화'는 직전 등록 시즌과의 변화만 설명한다. 비교할 시즌이 부족하면 '비교할 시즌 기록이 부족해 판단을 보류합니다.'라고 쓴다.
- '에이전시 의견'은 실제 기록에서 이어지는 다음 확인 사항이나 관리 방향만 최대 2개로 제시한다. 당연한 말이나 추상적인 조언은 쓰지 않는다.
- 타자는 타격 기록, 투수는 투구 기록을 중심으로 설명한다. 다른 유형의 기록이나 선수 프로필을 불필요하게 나열하지 않는다.
- 리그 평균 자료가 있을 때만 평균과 비교한다. 비교 기준이 없으면 리그 평균을 언급하지 않는다.
- 수치는 꼭 필요한 핵심 지표만 괄호 안에 보조로 표시한다. 각 수치가 무엇을 의미하는지 쉬운 말로 설명한다.
- 시장 가치와 계약 금액은 이 보고서에서 다시 평가하지 않는다.
- 자료가 가상 데이터라면 보고서 안에 '가상 데모 기록 기반'이라고 한 번만 간단히 표시한다.

[핵심 근거 자료 JSON]
{evidence_json}
"""


class AIReportError(RuntimeError):
    """AI 제공자 호출 오류와 다음 모델로 전환할 수 있는지에 대한 정보."""

    def __init__(
        self, message: str, *, status_code: int | None = None,
        error_status: str = "", retryable: bool = False,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.error_status = error_status
        self.retryable = retryable


def _json_safe(value: Any) -> Any:
    """Pandas/Numpy 값과 날짜를 JSON 직렬화 가능한 원시값으로 바꾼다."""
    if value is None:
        return None
    if isinstance(value, dict):
        return {str(k): _json_safe(v) for k, v in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [_json_safe(v) for v in value]
    if isinstance(value, (datetime, date, pd.Timestamp)):
        return value.isoformat()
    if hasattr(value, "item") and callable(value.item):
        try:
            value = value.item()
        except (ValueError, TypeError):
            pass
    if value is pd.NA:
        return None
    if isinstance(value, float) and (pd.isna(value) or value in (float("inf"), float("-inf"))):
        return None
    if pd.api.types.is_scalar(value):
        try:
            if pd.isna(value):
                return None
        except (TypeError, ValueError):
            pass
    if isinstance(value, (str, int, float, bool)):
        return value
    return str(value)


def _row_to_dict(row: Any, fields: list[str] | tuple[str, ...] | None = None) -> dict[str, Any]:
    if row is None:
        return {}
    data = row.to_dict() if hasattr(row, "to_dict") else dict(row)
    if fields is not None:
        data = {key: data.get(key) for key in fields if key in data}
    return _json_safe(data)


def _metric_summary(report: dict[str, Any] | None) -> dict[str, Any] | None:
    if not report:
        return None
    fields = (
        "player_name", "record_type", "season_year", "league", "team", "source_label",
        "sample_size_display", "sample_label", "sample_ok", "peer_count", "min_peers",
        "can_classify", "strengths", "areas_to_review", "neutral", "metrics", "notes",
        "is_synthetic",
    )
    return _row_to_dict(report, fields)


def _trend_summary(report: dict[str, Any] | None) -> dict[str, Any] | None:
    if not report:
        return None
    seasons = report.get("season_rows")
    changes = report.get("changes")
    return _json_safe({
        "player_name": report.get("player_name"),
        "record_type": report.get("record_type"),
        "league": report.get("league"),
        "data_source": report.get("data_source"),
        "is_synthetic": report.get("is_synthetic"),
        "summary": report.get("summary"),
        "summary_detail": report.get("summary_detail"),
        "season_rows": seasons.to_dict(orient="records") if isinstance(seasons, pd.DataFrame) else [],
        "changes": changes.to_dict(orient="records") if isinstance(changes, pd.DataFrame) else [],
        "notes": report.get("notes", []),
    })


def _valuation_summary(report: dict[str, Any] | None) -> dict[str, Any] | None:
    if not report:
        return None
    comparable_rows = report.get("comparables")
    comparables = comparable_rows.to_dict(orient="records") if isinstance(comparable_rows, pd.DataFrame) else []
    return _json_safe({
        "status": "산출 완료",
        "player_name": report.get("player_name"),
        "league": report.get("league"),
        "season_year": report.get("season_year"),
        "role_group": report.get("role_group"),
        "currency": report.get("currency"),
        "annual_estimate_low": report.get("estimate_low"),
        "annual_estimate_base": report.get("estimate_base"),
        "annual_estimate_high": report.get("estimate_high"),
        "comparable_count": report.get("comparable_count"),
        "performance_percentile": report.get("performance_percentile"),
        "confidence_label": report.get("confidence_label"),
        "evidence_label": report.get("evidence_label"),
        "multiplier": report.get("multiplier"),
        "method_notes": report.get("method_notes"),
        "comparables": comparables,
    })


def build_evidence_bundle(
    stats: pd.DataFrame,
    player: dict[str, Any],
    stat_id: int,
    comparables: pd.DataFrame | None = None,
    *,
    contracts: pd.DataFrame | None = None,
    sponsorships: pd.DataFrame | None = None,
    activities: pd.DataFrame | None = None,
    negotiation_context: dict[str, Any] | None = None,
    league_average_comparison: dict[str, Any] | None = None,
    min_pa: int = 100,
    min_ip: float = 30,
) -> dict[str, Any]:
    """기존 분석 모듈로 근거를 계산하고 AI에 전달할 범위로 정리한다."""
    if stats is None or stats.empty:
        raise ValueError("선수 시즌 기록이 없습니다.")
    matches = stats.loc[pd.to_numeric(stats["stat_id"], errors="coerce") == int(stat_id)]
    if matches.empty:
        raise ValueError("선택한 시즌 기록을 찾을 수 없습니다.")
    target = matches.iloc[0]
    player_id = int(player.get("player_id") or target.get("player_id"))
    if int(target.get("player_id")) != player_id:
        raise ValueError("선택한 선수와 시즌 기록의 연결이 일치하지 않습니다.")

    league = str(target.get("league") or "")
    record_type = str(target.get("record_type") or "")
    season_year = int(target.get("season_year"))
    data_source = str(target.get("data_source") or "manual")
    synthetic_flag = int(target.get("is_synthetic") or 0)

    # 리그 평균 비교가 전달된 경우에만
    # API에서 확보한 동일 리그·시즌·포지션 기준을 근거로 보고서에 포함한다.
    league_average_summary = _json_safe(league_average_comparison) if league_average_comparison else None

    # 선택 시즌 이후의 성적이 보고서에 섞이지 않도록 기간을 제한한다.
    player_history = stats.loc[
        (pd.to_numeric(stats["player_id"], errors="coerce") == player_id)
        & (stats["record_type"].astype(str) == record_type)
        & (stats["league"].fillna("").astype(str) == league)
        & (pd.to_numeric(stats["season_year"], errors="coerce") <= season_year)
    ].copy()
    if "data_source" in player_history.columns:
        player_history = player_history.loc[
            player_history["data_source"].fillna("manual").astype(str) == data_source
        ]
    if "is_synthetic" in player_history.columns:
        player_history = player_history.loc[
            pd.to_numeric(player_history["is_synthetic"], errors="coerce").fillna(0).astype(int) == synthetic_flag
        ]
    try:
        trend_report = trends.build_season_trend_report(
            player_history, player_id, record_type, min_pa=min_pa, min_ip=min_ip
        )
    except ValueError:
        trend_report = None

    target_fields = [
        "stat_id", "season_year", "league", "team", "record_type", "games", "plate_appearances",
        "at_bats", "hits", "home_runs", "rbi", "walks", "strikeouts", "stolen_bases", "avg", "obp",
        "slg", "ops", "innings_pitched", "wins", "losses", "saves", "holds", "pitch_strikeouts",
        "pitch_walks", "hits_allowed", "earned_runs", "era", "whip", "data_source", "is_synthetic",
    ]
    try:
        value_report = valuation.estimate_player_value(
            stats, player, int(stat_id), comparables if comparables is not None else pd.DataFrame(),
            min_pa=min_pa, min_ip=min_ip,
        )
        valuation_data = _valuation_summary(value_report)
        valuation_error = None
    except ValueError as exc:
        valuation_data = {"status": "산출 보류", "reason": str(exc)}
        valuation_error = str(exc)

    player_fields = [
        "player_id", "name", "original_name", "nationality", "position", "bats", "throws", "height_cm",
        "weight_kg", "current_team", "league", "agency_status", "career", "assigned_agent",
    ]
    bundle = {
        "report_scope": {
            "purpose": "선수 커리어 관리와 구단 계약 협상 준비를 위한 내부 검토 자료",
            "selected_stat_id": int(stat_id),
            "selected_season": season_year,
            "league": league,
            "record_type": record_type,
            "data_source": data_source,
            "data_type": "가상 합성 데이터" if synthetic_flag else "일반 등록 데이터",
            "created_for_report_version": "v0.8.6",
        },
        "player_profile": _row_to_dict(player, player_fields),
        "selected_season_record": _row_to_dict(target, target_fields),
        "season_trend_analysis": _trend_summary(trend_report),
        "league_average_analysis": league_average_summary,
        "market_value_analysis": valuation_data,
        "valuation_unavailable_reason": valuation_error,
        "agency_records": {
            "player_team_and_representation_contracts": (
                contracts.to_dict(orient="records") if isinstance(contracts, pd.DataFrame) else []
            ),
            "sponsorship_deals": (
                sponsorships.to_dict(orient="records") if isinstance(sponsorships, pd.DataFrame) else []
            ),
            "recent_activities": (
                activities.to_dict(orient="records") if isinstance(activities, pd.DataFrame) else []
            ),
        },
        "agent_negotiation_context": negotiation_context or {},
    }
    return _json_safe(bundle)


def _compact_player_report_evidence(evidence: dict[str, Any]) -> dict[str, Any]:
    """AI 선수 보고서에는 판단에 필요한 요약 근거만 전달한다."""
    # 기존의 단순 테스트/외부 호출 형식은 그대로 지원한다.
    if not any(key in evidence for key in ("report_scope", "player_profile", "selected_season_record")):
        return _json_safe(evidence)

    scope = evidence.get("report_scope") or {}
    profile = evidence.get("player_profile") or {}
    record = evidence.get("selected_season_record") or {}
    record_type = str(scope.get("record_type") or record.get("record_type") or "")
    if record_type == "투수":
        stat_fields = ("games", "innings_pitched", "era", "whip", "wins", "losses", "pitch_strikeouts", "saves", "holds")
        trend_fields = ("season_year", "sample_display", "era", "whip", "k_per_9", "bb_per_9")
        important_change_keys = {"era", "whip"}
    else:
        stat_fields = ("games", "plate_appearances", "avg", "ops", "home_runs", "rbi", "stolen_bases")
        trend_fields = ("season_year", "sample_display", "avg", "ops", "slg", "hr_per_600_pa")
        important_change_keys = {"ops"}

    trend = evidence.get("season_trend_analysis") or {}
    trend_rows = trend.get("season_rows") or []
    changes = trend.get("changes") or []
    compact_changes = []
    for item in changes:
        if item.get("key") in important_change_keys or (record_type == "투수" and item.get("key") in {"era", "whip"}):
            compact_changes.append({
                key: item.get(key) for key in (
                    "metric", "previous_year", "current_year", "previous_display",
                    "current_display", "direction",
                ) if item.get(key) is not None
            })
    league_average = evidence.get("league_average_analysis") or {}
    average_metrics = [
        {key: metric.get(key) for key in ("label", "player_value", "average_value", "comparison") if metric.get(key) is not None}
        for metric in (league_average.get("metrics") or [])[:4]
    ]

    compact: dict[str, Any] = {
        "선수": {
            key: profile.get(key) for key in ("name", "position", "current_team") if profile.get(key) not in (None, "")
        },
        "분석 기준": {
            key: scope.get(key) for key in ("selected_season", "league", "record_type", "data_type") if scope.get(key) not in (None, "")
        },
        "선택 시즌 주요 기록": {
            key: record.get(key) for key in stat_fields if record.get(key) is not None
        },
        "시즌 변화": {
            "요약": trend.get("summary"),
            "설명": trend.get("summary_detail"),
            "시즌별 핵심 지표": [
                {key: row.get(key) for key in trend_fields if row.get(key) is not None}
                for row in trend_rows[-3:]
            ],
            "주요 변화": compact_changes[:2],
        } if trend else None,
        "리그 평균 비교": {
            "요약": league_average.get("summary"),
            "비교 결과": average_metrics,
        } if league_average else None,
    }

    # 추가 관리 기록은 사용자가 외부 AI 전송을 선택했을 때만 전달한다.
    agency = evidence.get("agency_records") or {}
    if agency and any(agency.values()):
        compact["선택한 에이전시 관리 기록"] = {
            # 금액·메모·연락처는 보내지 않는다. 종류·상대·상태·기간만 전달한다.
            "계약": [
                {key: row.get(key) for key in ("contract_type", "counterparty", "contract_status", "start_date", "end_date") if row.get(key) is not None}
                for row in (agency.get("player_team_and_representation_contracts") or [])[-3:]
            ],
            "스폰서십": [
                {key: row.get(key) for key in ("deal_title", "sponsor_name", "deal_status", "start_date", "end_date") if row.get(key) is not None}
                for row in (agency.get("sponsorship_deals") or [])[-3:]
            ],
            "최근 활동": [
                {key: (str(row.get(key))[:140] if key == "description" else row.get(key))
                 for key in ("activity_date", "activity_type", "description") if row.get(key) is not None}
                for row in (agency.get("recent_activities") or [])[-3:]
            ],
        }
    context = evidence.get("agent_negotiation_context") or {}
    if context:
        selected_context = {key: context.get(key) for key in ("priorities", "agent_notes") if context.get(key) not in (None, "", [])}
        if selected_context:
            compact["담당자 메모"] = selected_context
    return _json_safe(compact)


def build_report_prompt(evidence: dict[str, Any]) -> str:
    safe_evidence = json.dumps(_compact_player_report_evidence(evidence), ensure_ascii=False, indent=2, allow_nan=False)
    return REPORT_TEMPLATE.format(evidence_json=safe_evidence)


def _request_json(url: str, headers: dict[str, str], payload: dict[str, Any], timeout: int, api_key: str) -> dict[str, Any]:
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    request = urllib.request.Request(url, data=body, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = response.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        raw_error = exc.read().decode("utf-8", errors="replace")[:900]
        raw_error = raw_error.replace(api_key, "[API KEY REDACTED]")
        try:
            detail = json.loads(raw_error)
            message = detail.get("error", {}).get("message") or detail.get("message") or "요청이 거부되었습니다."
        except (json.JSONDecodeError, AttributeError):
            message = "요청이 거부되었습니다. 응답 내용을 확인하세요."
        error_status = ""
        try:
            detail = json.loads(raw_error)
            error_status = str(detail.get("error", {}).get("status") or "")
        except (json.JSONDecodeError, AttributeError):
            pass
        retryable = exc.code in {408, 429, 500, 502, 503, 504} or exc.code == 404
        raise AIReportError(
            f"AI API 오류 (HTTP {exc.code}): {message}",
            status_code=exc.code, error_status=error_status, retryable=retryable,
        ) from None
    except urllib.error.URLError as exc:
        raise AIReportError(
            f"AI API에 연결하지 못했습니다: {getattr(exc, 'reason', '네트워크 오류')}",
            retryable=True,
        ) from None
    except TimeoutError:
        raise AIReportError("AI API 응답 시간이 초과되었습니다.", retryable=True) from None

    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        raise AIReportError("AI API가 JSON 형식이 아닌 응답을 반환했습니다.") from None


def _extract_gemini_text(response: dict[str, Any]) -> str:
    candidates = response.get("candidates") or []
    if not candidates:
        block = response.get("promptFeedback", {}).get("blockReason")
        suffix = f" (차단 사유: {block})" if block else ""
        raise AIReportError("Gemini가 보고서 내용을 반환하지 않았습니다." + suffix)
    parts = candidates[0].get("content", {}).get("parts", [])
    text = "\n".join(str(part.get("text", "")) for part in parts if part.get("text"))
    if not text.strip():
        raise AIReportError("Gemini 응답에서 보고서 텍스트를 찾을 수 없습니다.")
    return text.strip()


def _extract_groq_text(response: dict[str, Any]) -> str:
    choices = response.get("choices") or []
    if not choices:
        raise AIReportError("Groq가 보고서 내용을 반환하지 않았습니다.")
    text = choices[0].get("message", {}).get("content", "")
    if isinstance(text, list):
        text = "\n".join(str(part.get("text", "")) for part in text if isinstance(part, dict))
    if not str(text).strip():
        raise AIReportError("Groq 응답에서 보고서 텍스트를 찾을 수 없습니다.")
    return str(text).strip()


def _call_model(
    provider: str, model: str, api_key: str, prompt: str, timeout: int,
    system_instructions: str = SYSTEM_INSTRUCTIONS,
) -> str:
    """정해진 모델 하나에 보고서 생성을 요청한다."""
    if provider == "Gemini":
        model_id = urllib.parse.quote(model, safe="-")
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_id}:generateContent"
        payload = {
            "systemInstruction": {"parts": [{"text": system_instructions}]},
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            # Gemini 3.6+는 temperature 등 샘플링 값을 무시/폐기하므로 전달하지 않는다.
            "generationConfig": {"maxOutputTokens": 2200},
        }
        response = _request_json(
            url,
            {"Content-Type": "application/json", "x-goog-api-key": api_key},
            payload,
            int(timeout),
            api_key,
        )
        return _extract_gemini_text(response)

    url = "https://api.groq.com/openai/v1/chat/completions"
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": system_instructions},
            {"role": "user", "content": prompt},
        ],
        "temperature": 0.25,
        "max_completion_tokens": 2200,
        "stream": False,
    }
    response = _request_json(
        url,
        {"Content-Type": "application/json", "Authorization": f"Bearer {api_key}"},
        payload,
        int(timeout),
        api_key,
    )
    return _extract_groq_text(response)


def _generate_with_cascade(
    provider: str,
    api_key: str,
    prompt: str,
    *,
    system_instructions: str = SYSTEM_INSTRUCTIONS,
    timeout: int = 75,
    sleep_fn=time.sleep,
    jitter_fn=random.uniform,
    failure_label: str = "보고서 작성",
) -> ReportGenerationResult:
    """미리 정한 모델 순서로 생성하고 일시 오류 시 자동 전환한다.

    API 키 오류(401/403), 잘못된 요청(400), 결제·권한 문제 등은 모델 교체로
    해결되지 않으므로 자동 전환하지 않는다. 404(모델 미지원)와 일시 오류만
    다음 모델을 시도한다.
    """
    if not ai_enabled():
        raise AIReportError(AI_DISABLED_MESSAGE)
    if provider not in MODEL_CASCADES:
        raise ValueError("지원하는 AI 제공자는 Gemini 또는 Groq입니다.")
    key = str(api_key or "").strip()
    if not key:
        raise ValueError("API 키를 입력하거나 환경 변수에 설정하세요.")

    attempted: list[str] = []
    errors: list[str] = []
    models = MODEL_CASCADES[provider]

    for index, model in enumerate(models):
        attempted.append(model)
        try:
            if system_instructions == SYSTEM_INSTRUCTIONS:
                text = _call_model(provider, model, key, prompt, int(timeout))
            else:
                text = _call_model(provider, model, key, prompt, int(timeout),
                                   system_instructions=system_instructions)
            return ReportGenerationResult(text=text, model=model, attempted_models=tuple(attempted))
        except AIReportError as exc:
            errors.append(f"{model}: {exc}")
            has_next = index < len(models) - 1
            if not has_next or not (exc.retryable or exc.status_code == 404):
                break
            # 모델 전환 사이에 짧은 지수형 대기와 jitter를 적용해 재시도 집중을 완화한다.
            delay = min(0.8 * (2 ** index), 3.2) + float(jitter_fn(0.0, 0.25))
            sleep_fn(delay)

    if len(attempted) == 1 and errors:
        raise AIReportError(errors[-1]) from None
    details = " / ".join(errors)
    raise AIReportError(
        f"자동 대체 모델을 모두 시도했지만 {failure_label}에 실패했습니다. "
        f"시도 모델: {', '.join(attempted)}. 마지막 오류: {details}"
    ) from None


def generate_negotiation_report(
    provider: str,
    api_key: str,
    evidence: dict[str, Any],
    *,
    timeout: int = 75,
    sleep_fn=time.sleep,
    jitter_fn=random.uniform,
) -> ReportGenerationResult:
    """선수 분석 AI 보고서를 생성한다(기존 동작 유지)."""
    return _generate_with_cascade(
        provider, api_key, build_report_prompt(evidence),
        timeout=timeout, sleep_fn=sleep_fn, jitter_fn=jitter_fn,
    )


def provider_key_from_environment(provider: str) -> str:
    """환경 변수에서 키만 조회한다. 반환값은 호출자가 저장하지 않아야 한다.

    시연 모드에서는 키를 읽지도 않는다.
    """
    if not ai_enabled():
        return ""
    env_name = {"Gemini": "GEMINI_API_KEY", "Groq": "GROQ_API_KEY"}.get(provider)
    return os.getenv(env_name, "") if env_name else ""


LEAGUE_AVERAGE_SYSTEM = """당신은 야구 선수의 현재 기록을 같은 리그·시즌·포지션 평균과 비교해 쉽게 설명하는 보조자다.
전달된 비교 결과를 짧고 자연스러운 한국어로 풀어 쓴다.
반드시 지킬 규칙:
1. Python이 계산해 전달한 선수 기록과 평균만 사용한다. 새로운 수치나 통계를 계산하거나 만들어내지 않는다.
2. 첫 문장은 숫자가 아니라 분석의 의미로 시작한다. 예: '비교 선수들보다 공격 생산력이 높은 편입니다.'
3. 그다음 짧게 이유를 설명하고 OPS, 타율, 평균자책점 등 숫자는 보조 근거로만 제시한다.
4. 제공되지 않은 항목은 분석하지 않는다. 자료가 부족하면 그 사실을 설명한다.
5. 비교 기준이 일부 구단 자료이거나 전체 구단 자료가 아닌 경우 '리그 평균'이라고 표현하지 않는다. 다만 이 요청은 전체 구단 자료가 확인된 경우에만 전달되어야 한다.
6. 포지션 비교 자료가 실제로 제공된 경우에만 해당 포지션 평균이라고 말한다.
7. 미래 성적, 잠재력, 부상, 성격, 수비 능력 등 근거가 없는 내용을 추정하지 않는다.
8. 전문 용어는 최소화하고, 야구에 익숙하지 않은 사람도 이해할 수 있는 쉬운 한국어를 사용한다.
9. 3~6문장 이내로 간결하게 작성한다. 과장하거나 선수 평가를 단정하지 않는다.
"""

LEAGUE_AVERAGE_TEMPLATE = """아래 자료를 바탕으로 선수의 기록을 같은 리그·시즌·포지션 기준과 비교해 설명하라.

출력 순서:
1. 핵심 해석 한 문장
2. 잘하고 있는 부분
3. 더 살펴볼 부분
4. 비교 기준과 자료의 간단한 설명

숫자를 먼저 나열하지 말고 설명을 먼저 쓴다. 숫자는 괄호나 짧은 보조 문장으로 제시한다.
자료에 없는 평가 항목은 만들지 않는다.

[비교 자료 JSON]
{evidence_json}
"""


def build_league_average_prompt(comparison: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    """DB에 사전 저장된 리그 평균과 Python 비교 결과만 AI에 전달한다."""
    evidence = _json_safe({
        "player_name": comparison.get("player_name"),
        "league": comparison.get("league"),
        "season_year": comparison.get("season_year"),
        "position": comparison.get("position"),
        "record_type": comparison.get("record_type"),
        "summary": comparison.get("summary"),
        "sample_players": comparison.get("sample_players"),
        "team_count": comparison.get("team_count"),
        "average_source": comparison.get("average_source"),
        "fetched_at": comparison.get("fetched_at"),
        "metrics": comparison.get("metrics", []),
    })
    prompt = LEAGUE_AVERAGE_TEMPLATE.format(
        evidence_json=json.dumps(evidence, ensure_ascii=False, indent=2, allow_nan=False)
    )
    return prompt, evidence


def generate_league_average_explanation(
    provider: str,
    api_key: str,
    comparison: dict[str, Any],
    *,
    timeout: int = 60,
    sleep_fn=time.sleep,
    jitter_fn=random.uniform,
) -> ReportGenerationResult:
    """DB에 저장된 리그 평균 대비 선수 기록을 쉬운 한국어로 설명한다. 숫자 계산은 수행하지 않는다."""
    if not ai_enabled():
        raise AIReportError(AI_DISABLED_MESSAGE)
    if provider not in MODEL_CASCADES:
        raise ValueError("지원하는 AI 제공자는 Gemini 또는 Groq입니다.")
    key = str(api_key or "").strip()
    if not key:
        raise ValueError("AI API 키를 입력하거나 실행 환경에 설정하세요.")
    prompt, _ = build_league_average_prompt(comparison)
    attempted: list[str] = []
    errors: list[str] = []
    models = MODEL_CASCADES[provider]
    for index, model in enumerate(models):
        attempted.append(model)
        try:
            text = _call_model(
                provider, model, key, prompt, int(timeout),
                system_instructions=LEAGUE_AVERAGE_SYSTEM,
            )
            return ReportGenerationResult(text=text, model=model, attempted_models=tuple(attempted))
        except AIReportError as exc:
            errors.append(f"{model}: {exc}")
            has_next = index < len(models) - 1
            if not has_next or not (exc.retryable or exc.status_code == 404):
                break
            delay = min(0.8 * (2 ** index), 3.2) + float(jitter_fn(0.0, 0.25))
            sleep_fn(delay)
    raise AIReportError(
        f"AI 설명 작성에 실패했습니다. 시도 모델: {', '.join(attempted)}. 마지막 오류: {' / '.join(errors)}"
    ) from None


# ------------------------------------------------- CRM 업무 요약 (로드맵 v0.9.3)
CRM_SUMMARY_SYSTEM = """당신은 야구 에이전시 담당자의 업무를 정리해 주는 보조자다.
전달된 CRM 근거 자료만으로, 담당자가 오늘 무엇을 먼저 확인할지 짧게 정리한다.
반드시 지킬 규칙:
1. 전달된 JSON에 있는 사실과 수치만 사용한다. 계약금액, 성적, 날짜, 선수·구단 정보를 만들거나 추측하지 않는다.
2. Python이 계산한 건수·일수는 그대로 사용한다. AI가 다시 계산하거나 바꾸지 않는다.
3. 자료가 없거나 부족한 항목은 '자료 부족으로 판단 보류'라고 짧게 쓴다.
4. 이 글은 AI가 정리한 의견 초안이다. DB에 기록된 사실처럼 단정하지 말고, 업무를 자동 실행한 것처럼 쓰지 않는다. 다음 업무는 제안으로만 제시한다.
5. 서론, 인사말, 장황한 결론, 반복되는 주의 문구를 쓰지 않는다. 쉬운 한국어로 각 항목 최대 2개 bullet까지만 쓴다.
6. 가상·시뮬레이션 자료가 섞여 있으면 실제 기록처럼 표현하지 않는다.
"""

CRM_SUMMARY_TEMPLATE = """아래 CRM 근거 자료로 담당자 업무 요약을 작성하라.

아래 네 항목만, 반드시 이 순서로 작성한다.
# 오늘의 업무 요약
## 오늘 먼저 볼 일
## 계약·협상 확인 사항
## 미완료 업무 정리
## 다음에 하면 좋은 일

작성 규칙:
- 전체 분량은 짧은 문장 8~12개 이내로 제한한다.
- '오늘 먼저 볼 일'은 기한 지난 업무, 오늘 마감, 임박한 중요 일정 순으로 근거가 있는 것만 쓴다. 없으면 '자료 부족으로 판단 보류'라고 쓴다.
- '계약·협상 확인 사항'은 만료 임박 계약과 진행 중·보류 협상에서 확인할 점만 쓴다. 금액을 새로 추정하지 않는다.
- '미완료 업무 정리'는 선수·담당자별로 묶어 핵심만 쓴다.
- '다음에 하면 좋은 일'은 시스템 제안과 기록에서 이어지는 후속 조치만 최대 2개 제안한다. 이미 등록된 업무를 새로 제안하지 않는다.
- 수치는 꼭 필요한 건수·일수만 보조로 표시한다.

[CRM 근거 자료 JSON]
{evidence_json}
"""


def build_crm_work_evidence(
    today: date | None = None,
    db_path=None,
    *,
    include_activity_details: bool = False,
) -> dict[str, Any]:
    """CRM 업무 요약용 근거를 Python으로 계산해 모은다.

    개인정보·민감 정보 최소화: 메모, 연락처, 계약·협상 금액, 희망 금액,
    내부 검토 최저선은 포함하지 않는다. 활동 설명(description)은 사용자가
    명시적으로 선택한 경우에만 140자까지 포함한다.
    """
    from . import automation, negotiations as ng, repository as repo

    today = today or date.today()
    attention = automation.attention_summary(today=today, db_path=db_path)
    suggestions = automation.detect_suggestions(today=today, db_path=db_path)
    tasks = repo.list_tasks(db_path=db_path)
    open_tasks = (
        tasks[tasks["task_status"] != "완료"].head(15) if not tasks.empty else tasks
    )
    expiring = repo.contract_deadlines(today=today, db_path=db_path)
    negotiations = ng.list_negotiations(db_path=db_path)
    active_negotiations = (
        negotiations[negotiations["status"].isin(["진행 중", "보류"])].head(10)
        if not negotiations.empty else negotiations
    )
    activities = repo.list_activities(limit=10, db_path=db_path)

    def _rows(frame, fields):
        if frame is None or frame.empty:
            return []
        return [
            {key: row.get(key) for key in fields if row.get(key) is not None}
            for row in frame.to_dict(orient="records")
        ]

    activity_rows = []
    for row in _rows(activities, ("player_name", "activity_type", "activity_date",
                                   "assigned_agent", "description")):
        if not include_activity_details:
            row.pop("description", None)
        elif row.get("description"):
            row["description"] = str(row["description"])[:140]
        activity_rows.append(row)

    evidence = {
        "기준일": today.isoformat(),
        "업무 현황": {
            "기한 지난 업무": attention["overdue"],
            "오늘 마감 업무": attention["due_today"],
            "3일 이내 마감인 중요 업무": [
                {key: row.get(key) for key in
                 ("player_name", "title", "due_date", "assigned_agent")}
                for row in attention["upcoming_important"]
            ],
        },
        "미완료 업무": _rows(open_tasks, (
            "player_name", "title", "due_date", "priority", "task_status",
            "assigned_agent")),
        "시스템 후속 업무 제안": [
            {key: item.get(key) for key in
             ("player_name", "title", "reason", "suggested_due_date", "priority")}
            for item in suggestions[:10]
        ],
        "만료 주의 계약": _rows(expiring.head(10) if not expiring.empty else expiring, (
            "player_name", "contract_type", "counterparty", "end_date",
            "days_left", "deadline_label")),
        "진행 중·보류 협상": _rows(active_negotiations, (
            "player_name", "club_name", "status", "start_date", "assigned_agent")),
        "최근 활동": activity_rows,
    }
    return _json_safe(evidence)


def build_crm_summary_prompt(evidence: dict[str, Any]) -> str:
    safe = json.dumps(_json_safe(evidence), ensure_ascii=False, indent=2,
                      allow_nan=False)
    return CRM_SUMMARY_TEMPLATE.format(evidence_json=safe)


def generate_crm_summary(
    provider: str,
    api_key: str,
    evidence: dict[str, Any],
    *,
    timeout: int = 75,
    sleep_fn=time.sleep,
    jitter_fn=random.uniform,
) -> ReportGenerationResult:
    """CRM 업무 요약을 생성한다. 키가 없으면 호출 전에 오류를 낸다."""
    return _generate_with_cascade(
        provider, api_key, build_crm_summary_prompt(evidence),
        system_instructions=CRM_SUMMARY_SYSTEM,
        timeout=timeout, sleep_fn=sleep_fn, jitter_fn=jitter_fn,
        failure_label="업무 요약 작성",
    )
