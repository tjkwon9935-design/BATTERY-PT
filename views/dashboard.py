import streamlit as st

from diamond_rep import repository as repo
from diamond_rep import negotiations as ng
from diamond_rep import theme as t
from diamond_rep.constants import EXPIRING_DAYS

t.page_header("대시보드")
stats = repo.dashboard_stats()

if stats["total_players"] == 0:
    st.info("등록된 선수가 없습니다. 새 프로젝트라면 기본 데이터 초기화 상태를 확인해 주세요.")
contracts = stats["contract_counts"]
t.kpi_row([
    dict(label="총 관리 선수", value=stats["managed"], icon="groups", tone="info",
         sub=f"관리 중 {stats['managed']}명"),
    dict(label="관리 종료 선수", value=stats["closed"], icon="archive", tone="muted",
         sub=f"관리 중 {stats['managed']}명"),
    dict(label="체결 계약", value=contracts["체결"], icon="verified", tone="success",
         sub=f"협상중 {contracts['협상중']}건"),
    dict(label="계약 만료 주의", value=len(stats["contract_deadlines"]), icon="schedule", tone="warning",
         sub=f"종료일 경과 또는 {EXPIRING_DAYS}일 이내"),
])

agency_summary = repo.sponsorship_summary()
active_agents = len(repo.list_agents(status="활동"))
active_sponsorships = agency_summary["deal_counts"]["체결"]
negotiation_rows = ng.list_negotiations()
active_negotiations = int(negotiation_rows["status"].isin(ng.OPEN_STATUSES).sum()) if not negotiation_rows.empty else 0
signed_negotiations = int((negotiation_rows["status"] == "계약 성사").sum()) if not negotiation_rows.empty else 0
t.kpi_row([
    dict(label="활동 에이전트", value=active_agents, icon="support_agent", tone="info", sub="에이전트 디렉터리"),
    dict(label="진행·보류 협상", value=active_negotiations, icon="handshake", tone="warning", sub=f"계약 성사 {signed_negotiations}건"),
    dict(label="등록 스폰서", value=agency_summary["sponsor_count"], icon="business", tone="info", sub="광고주 및 후원 기업"),
    dict(label="체결 스폰서십", value=active_sponsorships, icon="handshake", tone="success", sub=f"협상중 {agency_summary['deal_counts']['협상중']}건"),
])

st.write("")
left, right = st.columns([2, 3], gap="large")
with left:
    total = sum(contracts.values())
    tones = {"체결": "success", "협상중": "info", "만료": "muted", "해지": "danger"}
    body = t.bar_rows([(s, n, tones[s]) for s, n in contracts.items()], total)
    if not stats["contract_deadlines"].empty:
        overdue_contracts = int((stats["contract_deadlines"]["days_left"] < 0).sum())
        body += (f'<div class="dr-callout">{t.icon("warning")}<span>종료일 경과 {overdue_contracts}건 · '
                 f'만료 임박 {len(stats["contract_deadlines"]) - overdue_contracts}건</span></div>')
    t.card("계약 현황 요약", body, f"전체 {total}건 · 계약 상태별 분포")
with right:
    t.card("선수 관리 현황", f"<p>관리 중 {stats['managed']}명 · 관리 종료 {stats['closed']}명</p>", "선수 상태별 요약")

st.write("")
a, b = st.columns([3, 2], gap="large")
with a:
    items = "".join(
        t.feed_item(t.ACTIVITY_ICONS.get(r["activity_type"], "edit_note"),
                    f"{r['player_name']} — {r['activity_type']}",
                    (r["description"] or "").split("\n")[0][:90],
                    t.fmt_date(r["activity_date"]), r["assigned_agent"])
        for r in t.records(stats["recent_activities"]))
    t.card("최근 에이전시 활동", items or '<div class="dr-empty-inline">기록된 활동이 없습니다.</div>',
           "선수 면담, 계약 업데이트 및 구단 협상 내역")
with b:
    items = "".join(
        t.feed_item("event", r["title"], r["player_name"], t.fmt_date(r["due_date"]),
                    f"{r['priority']} · {r['assigned_agent'] or '담당 미지정'}")
        for r in t.records(stats["upcoming_tasks"]))
    t.card("예정 업무 및 마감일", items or '<div class="dr-empty-inline">예정된 업무가 없습니다.</div>',
           "미완료 업무의 예정일 기준")


if stats["task_summary"]["overdue"]:
    t.render(f'<div class="dr-callout">{t.icon("warning")}<span>기한이 지난 미완료 업무가 '
             f'<b>{stats["task_summary"]["overdue"]}건</b> 있습니다. 일정 및 업무 메뉴에서 확인하세요.</span></div>')

if not stats["contract_deadlines"].empty:
    t.section_title("계약 만료 주의", f"이미 종료일이 지났거나 {EXPIRING_DAYS}일 이내 만료되는 체결 계약")
    t.table(t.records(stats["contract_deadlines"]), [
        ("선수", lambda r: t.player_cell(r["player_name"])),
        ("계약 유형", lambda r: t.two_line(r["contract_type"], r["counterparty"])),
        ("종료일", lambda r: f'<span class="dr-num">{t.fmt_date(r["end_date"])}</span>'),
        ("상태 확인", lambda r: t.badge(r["deadline_label"], "danger" if r["days_left"] < 0 else "warning")),
        ("남은 기간", lambda r: t.badge(f'{abs(int(r["days_left"]))}일 경과' if r["days_left"] < 0 else f'D-{int(r["days_left"])}', "danger" if r["days_left"] < 0 else "warning")),
    ])
