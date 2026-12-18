"""AI 업무 요약 (로드맵 v0.9.3): CRM 근거로 오늘 볼 일을 정리한다.

- 메모·연락처·계약/협상 금액은 외부 AI에 보내지 않는다.
- 활동 설명은 사용자가 선택한 경우에만 포함한다(기본 제외).
- API 키는 환경 변수/Secrets 또는 입력값만 사용하고 저장하지 않는다.
- 결과는 AI 의견 초안이며 DB 기록과 구분해 표시한다.
"""
from __future__ import annotations

import streamlit as st

from diamond_rep import ai_reports
from diamond_rep import theme as t
from diamond_rep.demo_mode import AI_DISABLED_MESSAGE, ai_enabled
from views import ai_report_ui


def _configured_key(provider: str) -> str:
    if not ai_enabled():
        return ""
    env_key = ai_reports.provider_key_from_environment(provider)
    secret_name = "GEMINI_API_KEY" if provider == "Gemini" else "GROQ_API_KEY"
    try:
        secret_key = str(st.secrets.get(secret_name, "") or "")
    except Exception:
        secret_key = ""
    return env_key or secret_key


def render_crm_ai_summary() -> None:
    t.section_title(
        "AI 업무 요약",
        "미완료 업무·만료 주의 계약·진행 중 협상·최근 활동을 근거로 오늘 먼저 볼 일을 정리합니다. "
        "메모·연락처·금액은 보내지 않습니다.",
    )
    ai_report_ui.principle_card()
    # AI 호출 전에도 Python 근거 건수를 먼저 보여준다(외부 전송 없음).
    try:
        preview = ai_reports.build_crm_work_evidence(include_activity_details=False)
        t.section_title("오늘 요약에 들어갈 근거", f"기준일 {preview.get('기준일', '-')} · 아래 건수는 DB 기록에서 계산한 값입니다.")
        ai_report_ui.crm_evidence_overview(preview)
    except Exception:
        t.note("근거 건수를 미리 불러오지 못했습니다. 요약 만들기를 누르면 다시 계산합니다.")
    if not ai_enabled():
        st.info(AI_DISABLED_MESSAGE)
        return
    provider = st.selectbox("AI 제공자", ["Gemini", "Groq"], key="crm_ai_provider")
    configured = _configured_key(provider)
    entered_key = st.text_input(
        "API 키", type="password",
        placeholder="직접 입력하거나 실행 환경에 미리 설정하세요.",
        key=f"crm_ai_api_key_{provider}",
    )
    if configured:
        st.caption("실행 환경에 API 키가 설정되어 있습니다. 키는 데이터베이스에 저장하지 않습니다.")
    else:
        st.caption("API 키가 없으면 요약을 만들 수 없습니다. 키는 데이터베이스에 저장하지 않습니다.")
    include_details = st.checkbox(
        "최근 활동 설명까지 포함 (선택)", value=False, key="crm_ai_include_details",
        help="기본값은 제외입니다. 켜면 최근 활동 설명이 외부 AI 서비스로 전달됩니다.",
    )
    if st.button("AI 업무 요약 만들기", type="primary", key="crm_ai_generate"):
        api_key = entered_key.strip() or configured
        if not api_key:
            st.error("Gemini 또는 Groq API 키가 필요합니다. 키를 입력하거나 실행 환경에 설정하세요.")
        else:
            try:
                with st.spinner("CRM 근거 자료를 정리하고 AI 요약을 작성하고 있습니다..."):
                    evidence = ai_reports.build_crm_work_evidence(
                        include_activity_details=include_details)
                    generation = ai_reports.generate_crm_summary(provider, api_key, evidence)
                st.session_state["crm_ai_summary_result"] = {
                    "provider": provider,
                    "model": generation.model,
                    "fallback_used": generation.fallback_used,
                    "attempted_models": list(generation.attempted_models),
                    "markdown": generation.text,
                    "evidence": evidence,
                }
            except (ValueError, ai_reports.AIReportError) as exc:
                st.error(str(exc))

    current = st.session_state.get("crm_ai_summary_result")
    if current:
        t.section_title("AI 업무 요약 결과", "근거 건수를 확인한 뒤 의견 초안을 읽어보세요.")
        ai_report_ui.meta_card([
            ("기준일", str((current.get("evidence") or {}).get("기준일") or "-")),
            ("AI 제공자 / 모델", f"{current['provider']} / {current['model']}"),
            ("대체 모델 사용", "예 — " + " → ".join(current.get("attempted_models", []))
             if current.get("fallback_used") else "아니요"),
            ("요약 성격", "AI 의견 초안 (DB 기록 사실과 구분해 확인, 최종 판단은 담당자)"),
        ], title="요약 정보")
        ai_report_ui.crm_evidence_overview(current["evidence"])
        t.section_title("AI 의견 초안")
        ai_report_ui.report_body(current["markdown"], key="ai-report-body-crm")
        with st.expander("AI에 전달한 근거 자료 확인", expanded=False):
            st.json(current["evidence"], expanded=False)
