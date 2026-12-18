"""BATTERY 대시보드 — Modern B2B CRM 스타일 홈 화면.

선수·계약·협상·업무 현황을 PC 화면 비율에 맞춰 한눈에 보여준다.
"""
from __future__ import annotations

from datetime import date

import pandas as pd
import streamlit as st

from diamond_rep import automation
from diamond_rep import negotiations as ng
from diamond_rep import repository as repo
from diamond_rep import theme as t
from diamond_rep.ui import show_flash
from views.task_suggestions import attention_card, render_suggestions

NEGOTIATION_TONES = {"진행 중": "success", "보류": "warning", "계약 성사": "info", "결렬": "muted"}


def _latest_offer(negotiation_id: int) -> dict | None:
    offers = ng.list_offers(negotiation_id)
    if offers.empty:
        return None
    return offers.iloc[-1].to_dict()


def _dday(due) -> str:
    try:
        days = (pd.Timestamp(due).date() - date.today()).days
    except Exception:
        return "-"
    return "D-day" if days == 0 else f"D-{days}" if days > 0 else f"D+{abs(days)}"


def run() -> None:
    stats = repo.dashboard_stats()
    contract_counts = stats.get("contract_counts", {})
    expiring = stats.get("expiring", pd.DataFrame())
    negotiations = ng.list_negotiations()
    active_negotiations = (
        negotiations[negotiations["status"].isin(["진행 중", "보류"])]
        if not negotiations.empty else negotiations
    )
    ongoing = int((negotiations["status"] == "진행 중").sum()) if not negotiations.empty else 0
    on_hold = int((negotiations["status"] == "보류").sum()) if not negotiations.empty else 0

    t.page_header("대시보드", "오늘 먼저 결정할 일부터 보여드려요.")
    show_flash()

    # 시안 A: 오늘 확인할 것 3칸 → 시스템 제안 → KPI 순으로 결정할 일을 먼저 둔다.
    # 제안은 승인해야만 실제 업무가 된다 (로드맵 v0.9.2).
    attention = automation.attention_summary()
    t.section_title("오늘 확인할 것")
    t.attention_cards([
        attention_card("기한 지남", "red", attention["overdue_tasks"],
                       "기한 지난 업무가 없어요", "밀린 업무 없이 잘 챙기고 있어요"),
        attention_card("오늘 마감", "navy", attention["due_today_tasks"],
                       "오늘 마감 업무가 없어요", "업무 관리에서 새 업무를 등록할 수 있어요"),
        attention_card("3일 이내", "gold", attention["upcoming_tasks"],
                       "3일 이내 마감 업무가 없어요", "가까운 마감은 아직 없어요"),
    ])
    if attention["upcoming_important"]:
        items = "".join(
            t.feed_item("priority_high", f"{row['player_name']} · {row['title']}", None,
                        _dday(row["due_date"]), row.get("assigned_agent"))
            for row in attention["upcoming_important"][:5]
        )
        t.card("임박한 중요 일정 (우선순위 높음)", items)
    t.section_title("시스템 제안",
                    "계약 만료·협상 정체·후속 기록 없음을 실제 기록에서 감지한 제안입니다. "
                    "승인해야 업무가 돼요.")
    render_suggestions(key_prefix="dashboard_suggestion")

    t.kpi_row([
        dict(label="관리 중인 선수", value=f"{stats.get('managed', 0)}명",
             sub=f"관리 종료 {stats.get('closed', 0)}명", icon="groups", tone="info"),
        dict(label="진행 중 협상", value=f"{ongoing}건",
             sub=f"보류 {on_hold}건", icon="handshake", tone="success"),
        dict(label="체결 계약", value=f"{contract_counts.get('체결', 0)}건",
             sub=f"협상중 {contract_counts.get('협상중', 0)}건", icon="description", tone="info"),
        dict(label="만료 주의", value=f"{len(expiring)}건",
             sub="90일 이내 만료", icon="schedule", tone="warning"),
    ])

    left, right = st.columns([1.7, 1], gap="large")
    with left:
        t.section_title("구단 협상 현황", "진행 중이거나 보류 중인 구단 협상입니다.")
        if active_negotiations.empty:
            st.info("진행 중인 구단 협상이 없습니다. 계약 및 사업 관리에서 협상을 등록해 보세요.")
        else:
            players = repo.list_players()
            position_by_id = (
                dict(zip(players["player_id"], players["position"])) if not players.empty else {}
            )
            rows = []
            for row in t.records(active_negotiations.head(6)):
                offer = _latest_offer(int(row["negotiation_id"]))
                rows.append({
                    "player": t.player_cell(
                        row.get("player_name"),
                        position_by_id.get(row.get("player_id")),
                        row.get("portrait_key"),
                    ),
                    "club": row.get("club_name"),
                    "offer": (
                        f"연 {t.fmt_money(offer['annual_amount'], row.get('currency'))}"
                        if offer else "-"
                    ),
                    "agent": row.get("assigned_agent") or "-",
                    "status": t.badge(row.get("status"), NEGOTIATION_TONES.get(row.get("status"), "neutral")),
                })
            t.table(rows, [
                ("선수", lambda r: r["player"]),
                ("구단", "club"),
                ("최근 제안", "offer"),
                ("담당자", "agent"),
                ("상태", lambda r: r["status"]),
            ])

        t.section_title("계약 현황")
        total = sum(contract_counts.values())
        t.card("계약 상태 분포", t.bar_rows(
            [(status, int(contract_counts.get(status, 0)), tone)
             for status, tone in [("체결", "success"), ("협상중", "info"), ("만료", "muted"), ("해지", "danger")]],
            total,
        ))

    with right:
        t.section_title("예정 업무")
        upcoming = stats.get("upcoming_tasks", pd.DataFrame())
        if upcoming is None or upcoming.empty:
            st.caption("예정된 업무가 없습니다. 업무 관리에서 새 업무를 등록할 수 있습니다.")
        else:
            items = "".join(
                t.feed_item(
                    "task_alt",
                    f"{row.get('player_name')} · {row.get('title')}",
                    None,
                    _dday(row.get("due_date")),
                    row.get("assigned_agent"),
                )
                for row in t.records(upcoming.head(5))
            )
            t.card("다가오는 마감", items)

        t.section_title("만료 주의 계약")
        if expiring is None or expiring.empty:
            st.caption("90일 이내 만료 예정인 계약이 없습니다.")
        else:
            items = "".join(
                t.feed_item(
                    "schedule",
                    f"{row.get('player_name')} · {row.get('contract_type')}",
                    None,
                    f"D-{int(row['days_left'])}" if pd.notna(row.get("days_left")) else "-",
                    row.get("counterparty"),
                )
                for row in t.records(expiring.head(5))
            )
            t.card("90일 이내 만료", items)

    activities = stats.get("recent_activities", pd.DataFrame())
    if activities is not None and not activities.empty:
        t.section_title("최근 활동")
        items = "".join(
            t.feed_item(
                t.ACTIVITY_ICONS.get(row.get("activity_type"), "edit_note"),
                f"{row.get('player_name')} · {row.get('description')}",
                None,
                t.fmt_date(row.get("activity_date")),
                row.get("assigned_agent"),
            )
            for row in t.records(activities.head(5))
        )
        t.card("선수 관련 기록", items)

    with st.expander("분석 기능 안내"):
        st.markdown(
            "- 선수의 시즌 성적은 선수 관리에서 직접 등록하거나 가져온 자료를 사용합니다.\n"
            "- 경기력 비교에는 해당 리그·시즌·포지션에 맞는 평균 자료를 사용합니다.\n"
            "- 리그 평균은 미리 조사해 DB에 저장한 연도별 자료를 사용하며, 평균 비교 시 외부 통계 API를 호출하지 않습니다.\n"
            "- AI는 계산된 결과를 쉬운 한국어로 설명하며, 새로운 통계나 금액을 만들어내지 않습니다."
        )


run()
