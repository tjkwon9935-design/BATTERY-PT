"""시스템 후속 업무 제안 목록 (로드맵 v0.9.2, 카드 표현은 시안 A).

대시보드와 업무 관리에서 함께 쓴다. 제안은 실제 데이터 근거와 함께 보여주고,
사용자가 "업무로 만들기"를 눌러야만 실제 업무가 생성된다.
감지·승인·무시·중복 방지 로직은 automation 모듈 그대로이며 표현만 바꾼다.
"""
from __future__ import annotations

from datetime import date

import streamlit as st

from diamond_rep import automation
from diamond_rep import repository as repo
from diamond_rep import theme as t
from diamond_rep.ui import flash

RULE_LABELS = {
    "contract_expiring": "계약 만료",
    "negotiation_stalled": "협상 정체",
    "meeting_followup": "후속 기록 없음",
}
PRIORITY_TONES = {"높음": "danger", "보통": "info", "낮음": "muted"}


def suggestion_headline(item: dict) -> str:
    """카드에서 가장 크게 보여줄 제안 이유 문장.

    automation이 실제 기록으로 만든 reason을 그대로 쓰고 선수 이름만 앞에 붙인다.
    없는 사실을 덧붙이거나 수치를 바꾸지 않는다.
    """
    reason = str(item.get("reason") or "").strip()
    name = str(item.get("player_name") or "").strip()
    if name and reason and not reason.startswith(name):
        return f"{name} 선수 · {reason}"
    return reason or str(item.get("title") or "")


def suggestion_meta(item: dict, team: str | None = None) -> str:
    """이유 문장 아래 맥락 한 줄: 구단·제안 종류·마감일·담당·만들 업무 제목."""
    parts = []
    if team:
        parts.append(str(team))
    parts.append(RULE_LABELS.get(item["rule"], item["rule"]))
    if item.get("suggested_due_date"):
        parts.append(f"제안 마감일 {t.fmt_date(item['suggested_due_date'])}")
    parts.append(f"담당 {item.get('assigned_agent') or '미지정'}")
    parts.append(f"만들 업무: {item['title']}")
    return " · ".join(parts)


def attention_card(label: str, tone: str, tasks: list[dict],
                   empty_headline: str, empty_meta: str,
                   today: date | None = None) -> dict:
    """시안 A "오늘 확인할 것" 카드 한 칸의 표시 자료.

    건수는 실제 업무 목록 길이, 대표 업무는 목록 첫 건(가장 급한 순으로
    정렬돼 넘어온다). 업무가 없으면 0건과 안내 문구를 보여준다.
    """
    today = today or date.today()
    if not tasks:
        return dict(label=label, tone=tone, count=0,
                    headline=empty_headline, meta=empty_meta)
    first = tasks[0]
    try:
        days = (date.fromisoformat(str(first["due_date"])[:10]) - today).days
    except (KeyError, TypeError, ValueError):
        dday = "기한 미정"
    else:
        dday = "오늘 마감" if days == 0 else f"D-{days}" if days > 0 else f"D+{abs(days)} 지남"
    player = first.get("player_name") or "선수 미지정"
    return dict(label=label, tone=tone, count=len(tasks),
                headline=first.get("title") or "제목 없는 업무",
                meta=f"{player} · {dday}")


def _player_lookup() -> dict[int, dict]:
    players = repo.list_players()
    if players.empty:
        return {}
    return {int(row["player_id"]): row for row in t.records(players)}


def render_suggestions(key_prefix: str = "suggestion") -> int:
    """제안 목록을 그리고 제안 건수를 반환한다."""
    suggestions = automation.detect_suggestions()
    if not suggestions:
        st.caption("지금 확인할 후속 업무 제안이 없습니다. 계약 만료·협상 정체·후속 기록이 감지되면 여기에 표시됩니다.")
        return 0

    lookup = _player_lookup()
    for item in suggestions:
        player = lookup.get(int(item["player_id"]), {})
        badge_html = t.badge(
            f"우선순위 {item['priority']}",
            PRIORITY_TONES.get(item["priority"], "neutral"),
        )
        # 시안 A: 카드(왼쪽) + 네이비 승인 버튼 + 조용한 무시 버튼(오른쪽).
        # Streamlit 버튼은 카드 HTML 안에 넣을 수 없어 같은 줄 오른쪽 열에 붙인다.
        card_col, approve_col, dismiss_col = st.columns([5.2, 1.5, 1.1], gap="small")
        with card_col:
            t.render(t.suggestion_card(
                suggestion_headline(item),
                suggestion_meta(item, player.get("current_team")),
                badge_html,
                player_name=item.get("player_name"),
                portrait_key=player.get("portrait_key"),
            ))
        safe_key = item["dedupe_key"].replace(":", "_")
        with approve_col:
            st.write("")
            if st.button("업무로 만들기", key=f"{key_prefix}_approve_{safe_key}",
                         type="primary", use_container_width=True):
                try:
                    automation.approve_suggestion(item)
                except ValueError as exc:
                    flash(str(exc), "warning")
                else:
                    flash(f"'{item['title']}' 업무를 등록했습니다. 생성 근거는 업무 설명에 남겼습니다.")
                st.rerun()
        with dismiss_col:
            st.write("")
            if st.button("이 제안 무시", key=f"{key_prefix}_dismiss_{safe_key}",
                         type="tertiary", use_container_width=True):
                automation.dismiss_suggestion(item)
                flash("제안을 무시했습니다. 같은 사유로는 다시 제안하지 않습니다.", "info")
                st.rerun()
        st.write("")
    return len(suggestions)
