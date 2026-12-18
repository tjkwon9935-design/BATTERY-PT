"""AI 보고서 공통 표시 부품 (v1.0.8).

원칙: 화면에 새로 보여주는 값은 이미 계산·저장된 근거(evidence)에서만
가져온다. 여기서 수치를 새로 만들지 않으며, 민감 정보(금액·메모·연락처)는
포함 여부만 배지로 알리고 값 자체는 표시하지 않는다.
"""
from __future__ import annotations

import streamlit as st

from diamond_rep import theme as t


# ------------------------------------------------------------------ 순수 요약
def _count(value) -> int:
    return len(value) if isinstance(value, (list, tuple)) else 0


def player_evidence_summary(evidence: dict | None) -> dict:
    """선수 AI 보고서 근거에서 화면 표시용 요약만 뽑는다."""
    evidence = evidence or {}
    scope = evidence.get("report_scope") or {}
    record = evidence.get("selected_season_record") or {}
    trend = evidence.get("season_trend_analysis") or {}
    league_avg = evidence.get("league_average_analysis") or {}
    valuation = evidence.get("market_value_analysis") or {}
    agency = evidence.get("agency_records") or {}
    context = evidence.get("agent_negotiation_context") or {}
    return {
        "season": scope.get("selected_season"),
        "league": scope.get("league"),
        "record_type": scope.get("record_type"),
        "data_type": scope.get("data_type"),
        "data_source": scope.get("data_source"),
        "team": record.get("team"),
        "trend_seasons": _count(trend.get("season_rows")),
        "trend_summary": trend.get("summary"),
        "trend_detail": trend.get("summary_detail"),
        "league_average_included": bool(league_avg),
        "league_average_summary": league_avg.get("summary") if league_avg else None,
        "league_average_metrics": _count(league_avg.get("metrics")) if league_avg else 0,
        "valuation_status": valuation.get("status"),
        "valuation_reason": valuation.get("reason") or evidence.get("valuation_unavailable_reason"),
        "comparable_count": valuation.get("comparable_count"),
        "confidence_label": valuation.get("confidence_label"),
        "evidence_label": valuation.get("evidence_label"),
        "contracts": _count(agency.get("player_team_and_representation_contracts")),
        "sponsorships": _count(agency.get("sponsorship_deals")),
        "activities": _count(agency.get("recent_activities")),
        "agency_included": bool(context.get("include_agency_records")),
        "priorities": list(context.get("priorities") or []),
        "has_target_amount": context.get("agent_target_annual_amount") is not None,
        "has_floor_amount": context.get("internal_review_floor_annual_amount") is not None,
        "has_notes": bool(context.get("agent_notes")),
    }


def crm_evidence_summary(evidence: dict | None) -> dict:
    """AI 업무 요약 근거에서 건수 요약만 뽑는다."""
    evidence = evidence or {}
    status = evidence.get("업무 현황") or {}
    return {
        "기준일": evidence.get("기준일"),
        "기한 지난 업무": status.get("기한 지난 업무"),
        "오늘 마감 업무": status.get("오늘 마감 업무"),
        "3일 이내 중요 업무": _count(status.get("3일 이내 마감인 중요 업무")),
        "미완료 업무": _count(evidence.get("미완료 업무")),
        "후속 업무 제안": _count(evidence.get("시스템 후속 업무 제안")),
        "만료 주의 계약": _count(evidence.get("만료 주의 계약")),
        "진행 중·보류 협상": _count(evidence.get("진행 중·보류 협상")),
        "최근 활동": _count(evidence.get("최근 활동")),
        "활동 설명 포함": any(
            isinstance(row, dict) and row.get("description")
            for row in (evidence.get("최근 활동") or [])
        ),
    }


# ------------------------------------------------------------------ 렌더링
def principle_card() -> None:
    """계산은 Python, 설명은 AI, 결정은 담당자라는 원칙을 카드로 보여준다."""
    steps = "".join(
        f'<div class="dr-ai-step"><span class="dr-ai-step-num">{i}</span>'
        f"<b>{t.esc(title)}</b><span>{t.esc(desc)}</span></div>"
        for i, (title, desc) in enumerate([
            ("Python이 계산", "성적 추세·리그 평균 비교·참고 범위를 먼저 계산합니다."),
            ("AI가 설명", "계산된 근거를 쉬운 문장으로 정리합니다. 수치를 새로 만들지 않습니다."),
            ("담당자가 결정", "보고서는 의견 초안입니다. 최종 판단은 담당자가 합니다."),
        ], start=1)
    )
    t.render(f'<div class="dr-card dr-ai-principle">{steps}</div>')


def scope_badges(included: list[str], excluded: list[str]) -> None:
    """AI에 포함/제외된 정보 범위를 배지로 보여준다(값은 표시하지 않음)."""
    inc = "".join(t.badge(f"포함 · {x}", "success") for x in included)
    exc = "".join(t.badge(f"제외 · {x}", "neutral") for x in excluded)
    t.render(
        '<div class="dr-ai-scope">'
        f'<div class="dr-ai-scope-row"><span class="dr-ai-scope-label">AI에 전달</span>{inc or t.badge("없음", "neutral")}</div>'
        f'<div class="dr-ai-scope-row"><span class="dr-ai-scope-label">전달하지 않음</span>{exc or t.badge("없음", "neutral")}</div>'
        "</div>"
    )


def report_body(markdown: str, *, key: str) -> None:
    """AI 보고서 본문을 기존 카드 디자인 안에 담아 보여준다."""
    with st.container(key=key):
        st.markdown(markdown)


def meta_card(rows: list[tuple[str, str]], title: str = "보고서 정보") -> None:
    t.card(title, t.info_grid([(k, t.esc(v)) for k, v in rows if t.has_value(v)]))


def evidence_overview(evidence: dict, currency: str = "") -> None:
    """근거 요약을 KPI + 2열 카드로 보여준다. 값은 evidence에서만 가져온다."""
    s = player_evidence_summary(evidence)
    valuation = (evidence or {}).get("market_value_analysis") or {}
    if valuation.get("status") == "산출 완료":
        from diamond_rep import valuation as val
        cur = valuation.get("currency") or currency
        range_text = (
            f"{val.format_money(valuation.get('annual_estimate_low'), cur)} ~ "
            f"{val.format_money(valuation.get('annual_estimate_high'), cur)}"
        )
        base_text = f"기준 {val.format_money(valuation.get('annual_estimate_base'), cur)}"
    else:
        range_text, base_text = "산출 보류", str(s["valuation_reason"] or "자료 부족")
    t.kpi_row([
        dict(label="분석 시즌", value=f"{s['season']}시즌" if s["season"] else "-",
             sub=f"{s['league'] or ''} · {s['record_type'] or ''}".strip(" ·"),
             icon="calendar_month", tone="info"),
        dict(label="시즌 추세 근거", value=f"{s['trend_seasons']}시즌",
             sub="선택 시즌 이전 기록만", icon="trending_up", tone="info"),
        dict(label="리그 평균 비교",
             value=f"{s['league_average_metrics']}개 지표" if s["league_average_included"] else "미포함",
             sub="DB 사전 저장 자료" if s["league_average_included"] else "해당 시즌 자료 없음",
             icon="leaderboard", tone="success" if s["league_average_included"] else "muted"),
        dict(label="연봉 참고 범위", value=range_text, sub=base_text,
             icon="payments", tone="warning" if valuation.get("status") == "산출 완료" else "muted"),
    ])

    left_rows = [
        ("데이터 구분", s["data_type"] or "-"),
        ("기록 출처", s["data_source"] or "-"),
        ("소속 구단(기록 기준)", s["team"] or "미입력"),
        ("비교자료", f"{s['comparable_count']}건" if s["comparable_count"] is not None else "산출 보류"),
        ("참고 등급", s["confidence_label"] or "-"),
        ("근거 구분", s["evidence_label"] or "-"),
    ]
    points = []
    if s["trend_summary"]:
        points.append(("success", "시즌 변화", s["trend_detail"] or s["trend_summary"]))
    if s["league_average_summary"]:
        points.append(("info", "리그 평균과 비교", s["league_average_summary"]))
    if valuation.get("status") != "산출 완료" and s["valuation_reason"]:
        points.append(("warning", "예상 금액 확인 보류", str(s["valuation_reason"])))
    if not points:
        points.append(("info", "근거 요약", "표시할 추세·평균 비교 요약이 없습니다."))

    c1, c2 = st.columns(2, gap="large")
    with c1:
        t.card("근거 자료 정보", t.info_grid([(k, t.esc(v)) for k, v in left_rows]))
    with c2:
        t.card("핵심 근거 한눈에", t.point_list(points))

    included = ["선수 프로필", "선택 시즌 기록", "시즌 추세"]
    if s["league_average_included"]:
        included.append("리그 평균 비교")
    if s["agency_included"]:
        included.append(
            f"관리 기록(계약 {s['contracts']}·스폰서십 {s['sponsorships']}·활동 {s['activities']})")
    if s["priorities"]:
        included.append("검토 항목: " + ", ".join(s["priorities"]))
    if s["has_notes"]:
        included.append("담당자 메모(입력분)")
    excluded = ["연락처", "API 키"]
    if not s["agency_included"]:
        excluded.append("계약·스폰서십·활동 기록")
    if not s["has_target_amount"]:
        excluded.append("희망 금액(미입력)")
    if not s["has_floor_amount"]:
        excluded.append("내부 검토 최저선(미입력)")
    scope_badges(included, excluded)


def crm_evidence_overview(evidence: dict) -> None:
    """AI 업무 요약 근거 건수를 KPI로 보여준다."""
    s = crm_evidence_summary(evidence)
    t.kpi_row([
        dict(label="기한 지난 업무", value=f"{s['기한 지난 업무'] or 0}건",
             sub="먼저 확인할 일", icon="warning", tone="warning"),
        dict(label="오늘 마감 업무", value=f"{s['오늘 마감 업무'] or 0}건",
             sub=f"3일 이내 중요 {s['3일 이내 중요 업무']}건", icon="today", tone="info"),
        dict(label="만료 주의 계약", value=f"{s['만료 주의 계약']}건",
             sub=f"진행·보류 협상 {s['진행 중·보류 협상']}건", icon="handshake", tone="info"),
        dict(label="후속 업무 제안", value=f"{s['후속 업무 제안']}건",
             sub=f"최근 활동 {s['최근 활동']}건 근거", icon="lightbulb", tone="success"),
    ])
    included = ["미완료 업무", "만료 주의 계약", "진행 중·보류 협상", "후속 업무 제안"]
    included.append("최근 활동 설명" if s["활동 설명 포함"] else "최근 활동(종류·날짜만)")
    scope_badges(included, ["메모", "연락처", "계약·협상 금액", "희망 금액", "내부 검토 최저선"])
