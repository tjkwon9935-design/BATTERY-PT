"""로드맵 v0.9.2 업무 자동화: 실제 CRM 데이터로 후속 업무를 감지해 "제안"만 한다.

원칙:
- 감지는 실제 DB 기록(계약 종료일, 협상 제안·이벤트 날짜, 활동 기록)만 근거로 한다.
- 제안은 사용자가 승인해야만 실제 업무(tasks)로 생성된다. 승인 전에는 어떤
  업무·계약·협상 상태도 변경하지 않는다.
- 같은 사유(dedupe_key)의 제안은 승인·무시 결정이 기록되면 다시 제안하지 않는다.
  상황이 바뀌면(새 제안 등록, 계약 종료일 변경 등) 키가 달라져 다시 제안될 수 있다.
- 이미 같은 제목의 미완료 업무가 있으면 중복 제안하지 않는다.
- 생성된 업무 설명에는 자동 제안 근거를 남긴다.
"""
from __future__ import annotations

from datetime import date, timedelta

from .constants import CONTRACT_ACTIVE, EXPIRING_DAYS
from .db import connect

# 감지 기준(일). 화면 안내와 테스트가 이 상수를 기준으로 한다.
CONTRACT_EXPIRING_DAYS = EXPIRING_DAYS          # 체결 계약 종료 90일 이내(경과 포함)
NEGOTIATION_STALLED_DAYS = 21                   # 마지막 제안/이벤트 후 21일 이상 무소식
MEETING_FOLLOWUP_DAYS = 3                       # 면담·미팅 후 3일이 지나도 후속 기록 없음
MEETING_LOOKBACK_DAYS = 60                      # 너무 오래된 미팅은 제안하지 않음
UPCOMING_IMPORTANT_DAYS = 3                     # 우선순위 높음 업무 마감 3일 이내

MEETING_ACTIVITY_TYPES = ("선수 면담", "구단 미팅")
ACTIVE_NEGOTIATION_STATUSES = ("진행 중", "보류")


def _parse(value) -> date | None:
    if not value:
        return None
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


def _decided_keys(db_path=None) -> set[str]:
    with connect(db_path) as conn:
        rows = conn.execute(
            "SELECT dedupe_key FROM task_suggestion_decisions").fetchall()
    return {row[0] for row in rows}


def _open_task_titles(db_path=None) -> set[tuple[int, str]]:
    with connect(db_path) as conn:
        rows = conn.execute(
            "SELECT player_id, title FROM tasks WHERE task_status <> '완료'").fetchall()
    return {(int(row[0]), row[1]) for row in rows}


def _suggestion(rule, dedupe_key, player_id, player_name, title, reason,
                due_date, priority, assigned_agent) -> dict:
    return {
        "rule": rule,
        "dedupe_key": dedupe_key,
        "player_id": int(player_id),
        "player_name": player_name,
        "title": title,
        "reason": reason,
        "suggested_due_date": due_date.isoformat() if due_date else None,
        "priority": priority,
        "assigned_agent": assigned_agent or None,
    }


def detect_suggestions(today: date | None = None, db_path=None) -> list[dict]:
    """후속 업무 제안 목록을 계산한다. DB에 아무것도 쓰지 않는다."""
    today = today or date.today()
    decided = _decided_keys(db_path)
    open_titles = _open_task_titles(db_path)
    suggestions: list[dict] = []

    def add(item: dict) -> None:
        if item["dedupe_key"] in decided:
            return
        if (item["player_id"], item["title"]) in open_titles:
            return
        suggestions.append(item)

    with connect(db_path) as conn:
        # 1) 계약 만료 임박/경과 → 재계약 검토 제안
        limit = today + timedelta(days=CONTRACT_EXPIRING_DAYS)
        contracts = conn.execute(
            """SELECT c.contract_id, c.player_id, p.name AS player_name,
                      p.assigned_agent, c.contract_type, c.counterparty, c.end_date
               FROM contracts c JOIN players p ON p.player_id = c.player_id
               WHERE c.contract_status = ? AND c.end_date IS NOT NULL
                 AND c.end_date <= ? AND p.agency_status = '관리 중'
               ORDER BY c.end_date""",
            (CONTRACT_ACTIVE, limit.isoformat())).fetchall()
        for row in contracts:
            end = _parse(row["end_date"])
            if end is None:
                continue
            days_left = (end - today).days
            if days_left < 0:
                reason = (f"{row['contract_type']} 종료일({end.isoformat()})이 "
                          f"{abs(days_left)}일 지났는데 계약 상태는 아직 '체결'입니다.")
                due = today + timedelta(days=3)
                priority = "높음"
            else:
                reason = (f"{row['contract_type']} 종료일({end.isoformat()})까지 "
                          f"{days_left}일 남았습니다.")
                due = min(today + timedelta(days=14), end) if days_left > 14 else today + timedelta(days=3)
                priority = "높음" if days_left <= 30 else "보통"
            add(_suggestion(
                "contract_expiring",
                f"contract_expiring:{row['contract_id']}:{end.isoformat()}",
                row["player_id"], row["player_name"],
                f"{row['player_name']} 재계약 검토",
                reason, due, priority, row["assigned_agent"]))

        # 2) 협상 장기 정체 → 진행 상황 확인 제안
        negotiations = conn.execute(
            """SELECT n.negotiation_id, n.player_id, p.name AS player_name,
                      n.club_name, n.status, n.start_date, n.assigned_agent,
                      (SELECT MAX(proposal_date) FROM negotiation_offers o
                        WHERE o.negotiation_id = n.negotiation_id) AS last_offer_date,
                      (SELECT MAX(event_date) FROM negotiation_events e
                        WHERE e.negotiation_id = n.negotiation_id) AS last_event_date
               FROM negotiations n JOIN players p ON p.player_id = n.player_id
               WHERE n.status IN (?, ?) AND p.agency_status = '관리 중'""",
            ACTIVE_NEGOTIATION_STATUSES).fetchall()
        for row in negotiations:
            last = max(
                (d for d in (_parse(row["last_offer_date"]),
                             _parse(row["last_event_date"]),
                             _parse(row["start_date"])) if d is not None),
                default=None)
            if last is None:
                continue
            idle_days = (today - last).days
            if idle_days < NEGOTIATION_STALLED_DAYS:
                continue
            add(_suggestion(
                "negotiation_stalled",
                f"negotiation_stalled:{row['negotiation_id']}:{last.isoformat()}",
                row["player_id"], row["player_name"],
                f"{row['player_name']} · {row['club_name']} 협상 진행 상황 확인",
                f"'{row['status']}' 협상인데 마지막 제안·기록({last.isoformat()}) 후 "
                f"{idle_days}일 동안 새 기록이 없습니다.",
                today + timedelta(days=3),
                "높음" if idle_days >= NEGOTIATION_STALLED_DAYS * 2 else "보통",
                row["assigned_agent"]))

        # 3) 면담·미팅 후 후속 기록 없음 → 후속 연락 제안
        #    선수별 가장 최근 면담/미팅만 보고, 그 뒤 활동 기록이 있거나
        #    후속 업무(next_action)가 이미 있으면 제안하지 않는다.
        meetings = conn.execute(
            """SELECT a.activity_id, a.player_id, p.name AS player_name,
                      a.activity_type, a.activity_date, a.next_action,
                      a.assigned_agent
               FROM activities a JOIN players p ON p.player_id = a.player_id
               WHERE a.activity_type IN (?, ?) AND p.agency_status = '관리 중'
               ORDER BY a.activity_date DESC, a.activity_id DESC""",
            MEETING_ACTIVITY_TYPES).fetchall()
        seen_players: set[int] = set()
        for row in meetings:
            player_id = int(row["player_id"])
            if player_id in seen_players:
                continue
            seen_players.add(player_id)
            met = _parse(row["activity_date"])
            if met is None or row["next_action"]:
                continue
            elapsed = (today - met).days
            if elapsed < MEETING_FOLLOWUP_DAYS or elapsed > MEETING_LOOKBACK_DAYS:
                continue
            later = conn.execute(
                """SELECT COUNT(*) FROM activities
                   WHERE player_id = ? AND (activity_date > ?
                        OR (activity_date = ? AND activity_id > ?))""",
                (player_id, met.isoformat(), met.isoformat(),
                 row["activity_id"])).fetchone()[0]
            if later:
                continue
            linked_task = conn.execute(
                "SELECT COUNT(*) FROM tasks WHERE source_activity_id = ?",
                (row["activity_id"],)).fetchone()[0]
            if linked_task:
                continue
            add(_suggestion(
                "meeting_followup",
                f"meeting_followup:{row['activity_id']}",
                player_id, row["player_name"],
                f"{row['player_name']} 후속 연락",
                f"{met.isoformat()} {row['activity_type']} 후 {elapsed}일이 지났지만 "
                "후속 활동 기록이나 후속 업무가 없습니다.",
                today + timedelta(days=3), "보통", row["assigned_agent"]))

    order = {"높음": 0, "보통": 1, "낮음": 2}
    suggestions.sort(key=lambda s: (order.get(s["priority"], 1),
                                    s["suggested_due_date"] or "9999-12-31"))
    return suggestions


def approve_suggestion(suggestion: dict, db_path=None) -> int:
    """제안을 승인해 실제 업무를 생성하고 결정을 기록한다. 업무 ID를 반환한다.

    이미 결정된 제안이면 업무를 만들지 않고 ValueError를 낸다(중복 생성 방지).
    """
    from . import repository as repo

    dedupe_key = suggestion["dedupe_key"]
    with connect(db_path) as conn:
        decided = conn.execute(
            "SELECT status FROM task_suggestion_decisions WHERE dedupe_key = ?",
            (dedupe_key,)).fetchone()
    if decided is not None:
        raise ValueError("이미 처리한 제안입니다. 새로고침 후 다시 확인하세요.")

    task_id = repo.add_task({
        "player_id": suggestion["player_id"],
        "title": suggestion["title"],
        "description": f"[자동 제안 근거] {suggestion['reason']}",
        "due_date": suggestion.get("suggested_due_date"),
        "priority": suggestion.get("priority") or "보통",
        "task_status": "대기",
        "assigned_agent": suggestion.get("assigned_agent"),
    }, db_path=db_path)
    with connect(db_path) as conn:
        conn.execute(
            """INSERT INTO task_suggestion_decisions
                   (dedupe_key, rule, player_id, status, created_task_id, reason)
               VALUES (?, ?, ?, '승인', ?, ?)""",
            (dedupe_key, suggestion["rule"], suggestion["player_id"],
             task_id, suggestion["reason"]))
    return int(task_id)


def dismiss_suggestion(suggestion: dict, db_path=None) -> None:
    """제안을 무시로 기록한다. 같은 사유로는 다시 제안하지 않는다."""
    with connect(db_path) as conn:
        conn.execute(
            """INSERT OR IGNORE INTO task_suggestion_decisions
                   (dedupe_key, rule, player_id, status, created_task_id, reason)
               VALUES (?, ?, ?, '무시', NULL, ?)""",
            (suggestion["dedupe_key"], suggestion["rule"],
             suggestion["player_id"], suggestion["reason"]))


def attention_summary(today: date | None = None, db_path=None) -> dict:
    """대시보드용: 오늘 처리할 업무·지연 업무·임박한 중요 일정 건수와 목록.

    시안 A의 "오늘 확인할 것" 3칸(기한 지남/오늘 마감/3일 이내)을 위해
    각 분류의 실제 업무 목록도 함께 반환한다. 3일 이내 목록은 오늘을 제외한
    내일부터 3일 뒤까지이며, 완료 업무는 어느 분류에도 넣지 않는다.
    upcoming_important(우선순위 높음만)는 AI 업무 요약이 쓰는 기존 의미를 유지한다.
    """
    from . import repository as repo

    today = today or date.today()
    summary = repo.task_summary(today=today, db_path=db_path)
    horizon = today + timedelta(days=UPCOMING_IMPORTANT_DAYS)
    task_sql = (
        """SELECT t.task_id, t.player_id, p.name AS player_name, t.title,
                  t.due_date, t.priority, t.assigned_agent
           FROM tasks t JOIN players p ON p.player_id = t.player_id
           WHERE t.task_status <> '완료' AND {condition}
           ORDER BY t.due_date,
                    CASE t.priority WHEN '높음' THEN 0 WHEN '보통' THEN 1 ELSE 2 END,
                    t.task_id""")
    with connect(db_path) as conn:
        important = conn.execute(
            """SELECT t.task_id, t.player_id, p.name AS player_name, t.title,
                      t.due_date, t.priority, t.assigned_agent
               FROM tasks t JOIN players p ON p.player_id = t.player_id
               WHERE t.task_status <> '완료' AND t.priority = '높음'
                 AND t.due_date BETWEEN ? AND ?
               ORDER BY t.due_date""",
            (today.isoformat(), horizon.isoformat())).fetchall()
        overdue_tasks = conn.execute(
            task_sql.format(condition="t.due_date < ?"),
            (today.isoformat(),)).fetchall()
        due_today_tasks = conn.execute(
            task_sql.format(condition="t.due_date = ?"),
            (today.isoformat(),)).fetchall()
        upcoming_tasks = conn.execute(
            task_sql.format(condition="t.due_date > ? AND t.due_date <= ?"),
            (today.isoformat(), horizon.isoformat())).fetchall()
    return {
        "overdue": summary["overdue"],
        "due_today": summary["due_today"],
        "upcoming_important": [dict(row) for row in important],
        "overdue_tasks": [dict(row) for row in overdue_tasks],
        "due_today_tasks": [dict(row) for row in due_today_tasks],
        "upcoming_tasks": [dict(row) for row in upcoming_tasks],
    }
