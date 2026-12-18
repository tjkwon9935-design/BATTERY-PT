"""BATTERY 디자인 시스템 (Stitch 시안 기반): 전역 CSS + HTML 컴포넌트 헬퍼.

- 모든 사용자 입력 텍스트는 esc()로 이스케이프한 뒤 HTML에 넣는다.
- 컴포넌트는 st.html()로 렌더링한다 (마크다운 파서를 거치지 않음).
/* ===== v1.0.3 디자인 통일: 표·폼·상세 가독성 ===== */
:root { --dr-muted:#4C5870; }
.stApp [data-testid="stCaptionContainer"] p {
  color:#4C5870; font-size:14.5px; line-height:1.6; font-weight:500;
}
.dr-note-line {
  color:#46536B; font-size:15px; line-height:1.65; font-weight:500;
  margin:8px 0 14px; padding:10px 14px; background:#FFFDF8;
  border:1px solid var(--dr-line); border-left:5px solid var(--dr-grass);
  border-radius:10px;
}
.dr-required-hint {
  display:inline-block; margin:2px 0 14px; padding:5px 14px; border-radius:999px;
  background:var(--dr-gold-soft); color:var(--dr-gold-deep);
  font-size:14px; font-weight:800; border:1px solid rgba(192,57,43,.35);
}
/* 표: 네이비 머리글, 줄무늬, 넉넉한 행 간격 */
.dr-table { font-size:15.5px; }
.dr-table th {
  background:var(--dr-navy); color:#F7F1DF; font-size:14px; font-weight:800;
  letter-spacing:.02em; padding:14px 16px; text-align:left; white-space:nowrap;
  border-bottom:3px solid var(--dr-gold);
}
.dr-table td { padding:14px 16px; line-height:1.55; color:var(--dr-ink); }
.dr-table tbody tr:nth-child(even) { background:#FCF9F2; }
.dr-table tbody tr:hover { background:var(--dr-gold-soft); }
.dr-td-num { text-align:right; white-space:nowrap; }
.dr-td-center { text-align:center; white-space:nowrap; }
.dr-money { font-weight:700; color:var(--dr-navy); }
.dr-badge { font-size:13.5px; padding:4px 13px; font-weight:800; white-space:nowrap; }
/* 폼: 카드 정리, 라벨·입력 가독성 */
.stApp [data-testid="stForm"] {
  padding:26px 28px; border:1px solid var(--dr-line); border-radius:18px;
  border-top:5px solid var(--dr-gold); background:#FFFFFF;
  box-shadow:0 2px 10px rgba(38,49,74,.06);
}
.stApp [data-testid="stWidgetLabel"] p {
  color:var(--dr-navy); font-size:15px; font-weight:800; line-height:1.45;
}
.stApp [data-baseweb="input"] > div, .stApp [data-baseweb="select"] > div,
.stApp [data-testid="stDateInput"] [data-baseweb="input"],
.stApp [data-testid="stNumberInputContainer"] {
  border:1.5px solid #D8CDB2; border-radius:11px; background:#FFFEFA; min-height:48px;
}
.stApp [data-baseweb="textarea"] {
  border:1.5px solid #D8CDB2; border-radius:11px; background:#FFFEFA;
}
.stApp input, .stApp textarea { font-size:16px !important; color:var(--dr-ink); }
.stApp [data-baseweb="input"]:focus-within, .stApp [data-baseweb="textarea"]:focus-within,
.stApp [data-baseweb="select"] > div:focus-within {
  border-color:var(--dr-grass); box-shadow:0 0 0 3px rgba(30,122,70,.16);
}
.stApp [data-testid="stFormSubmitButton"] button {
  min-height:50px; padding:10px 28px; font-size:16.5px; font-weight:800; border-radius:11px;
}
.stApp [data-testid="stMetricLabel"] p { color:#4C5870; font-size:14px; font-weight:800; }
.stApp [data-testid="stExpander"] summary { font-size:16px; padding:14px 18px; }
.stApp [data-testid="stAlert"] p { color:var(--dr-ink); }
.dr-sub, .dr-kpi-sub, .dr-pcard-meta { color:#4C5870; }
.dr-kv .dr-k { color:#4C5870; font-weight:800; }
.dr-kv .dr-v { color:var(--dr-ink); font-weight:600; }

"""
from __future__ import annotations

import html
import re
from datetime import date, datetime, timedelta
from typing import Callable, Iterable

import pandas as pd
import streamlit as st

from .constants import CONTRACT_STATUSES, PLAYER_STATUSES
from .portraits import portrait_data_uri

WEEKDAYS = "월화수목금토일"

# ------------------------------------------------------------------ 포맷
def has_value(value) -> bool:
    return value is not None and not pd.isna(value) and value != ""


def esc(value) -> str:
    return html.escape(str(value)) if has_value(value) else ""


def fmt_date(value) -> str:
    """'2026-12-14' -> '2026.12.14' (연도만 있으면 그대로)."""
    if not has_value(value):
        return "-"
    return str(value).replace("-", ".")


def fmt_money(amount, currency) -> str:
    if not has_value(amount):
        return "-"
    amount = float(amount)
    if currency == "USD":
        return f"${amount:,.0f}"
    if currency == "JPY":
        return f"¥{amount:,.0f}"
    if amount >= 1e8:  # KRW: 억 단위 (소수 첫째 자리까지, 끝자리 0 제거)
        eok = amount / 1e8
        return f"₩{eok:.1f}".rstrip("0").rstrip(".") + "억"
    if amount >= 1e4:  # KRW: 만원 단위 (예: 5,000,000 -> ₩500만)
        man = amount / 1e4
        return f"₩{man:,.1f}".rstrip("0").rstrip(".") + "만"
    return f"₩{amount:,.0f}"


def age_from_birth(birth) -> str:
    if not has_value(birth):
        return ""
    try:
        born = datetime.strptime(str(birth), "%Y-%m-%d").date()
    except ValueError:
        return ""
    today = date.today()
    return f"만 {today.year - born.year - ((today.month, today.day) < (born.month, born.day))}세"


def today_label(today: date | None = None) -> str:
    today = today or date.today()
    return f"{today:%Y.%m.%d} ({WEEKDAYS[today.weekday()]})"


# ------------------------------------------------------------------ 톤
PLAYER_STATUS_TONES = {"관리 중": "success", "관리 종료": "muted"}
CONTRACT_TONES = {"협상중": "info", "체결": "success", "만료": "muted", "해지": "danger"}
# 상태 문구 공통 톤 (v1.0.3): 표·상세 어디서든 같은 색 의미로 표시한다.
STATUS_TONES = {
    "체결": "success", "완료": "success", "계약 성사": "success", "활동": "success",
    "등록": "success", "인증 정보 등록": "success", "관리 중": "success",
    "협상중": "info", "협상 중": "info", "진행 중": "info", "진행": "info",
    "심사 중": "info", "제안": "warning", "보류": "warning", "주의": "warning",
    "만료 임박": "warning", "기한 지남": "danger", "해지": "danger", "결렬": "danger",
    "만료": "muted", "관리 종료": "muted", "미등록": "muted", "가상 데모": "neutral",
}
ACTIVITY_ICONS = {"전화/이메일": "mail", "선수 면담": "groups", "구단 미팅": "handshake",
                  "계약 협상": "description", "기타": "edit_note"}


def badge(text, tone: str = "neutral") -> str:
    return f'<span class="dr-badge dr-{tone}">{esc(text)}</span>'


def player_status_badge(status) -> str:
    return badge(status, PLAYER_STATUS_TONES.get(status, "neutral"))


def contract_badge(status) -> str:
    return badge(status, CONTRACT_TONES.get(status, "neutral"))


def status_badge(status) -> str:
    """상태 문구를 공통 톤의 알약 배지로. 빈 값은 '-'로 표시한다."""
    if not has_value(status):
        return "-"
    return badge(status, STATUS_TONES.get(str(status), "neutral"))


def note(text) -> None:
    """흐릿한 캡션 대신 읽히는 안내 한 줄 (v1.0.3)."""
    if has_value(text):
        render(f'<p class="dr-note-line">{esc(text)}</p>')


def icon(name: str, cls: str = "") -> str:
    return f'<span class="dr-ico {cls}" aria-hidden="true">{name}</span>'


def avatar(name, portrait_key=None) -> str:
    data_uri = portrait_data_uri(portrait_key) if has_value(portrait_key) else None
    if data_uri:
        return f'<img class="dr-avatar dr-avatar-photo" src="{data_uri}" alt="{esc(name)} 프로필 이미지">'
    return f'<span class="dr-avatar">{esc(str(name)[:1])}</span>'


def agent_avatar(name, portrait_key=None) -> str:
    """에이전트 사진이 있으면 사진, 없으면 이니셜 아바타."""
    from .agent_portraits import agent_portrait_path, default_agent_portrait_key
    path = agent_portrait_path(portrait_key) or agent_portrait_path(default_agent_portrait_key(name))
    if path is not None:
        import base64
        uri = "data:image/webp;base64," + base64.b64encode(path.read_bytes()).decode("ascii")
        return f'<img class="dr-avatar dr-avatar-photo" src="{uri}" alt="{esc(name)} 프로필 이미지">'
    return avatar(name)


def player_cell(name, sub=None, portrait_key=None) -> str:
    sub_html = f'<span class="dr-sub">{esc(sub)}</span>' if has_value(sub) else ""
    return (f'<div class="dr-player">{avatar(name, portrait_key)}<div class="dr-player-text">'
            f'<span class="dr-strong">{esc(name)}</span>{sub_html}</div></div>')


def two_line(main, sub=None) -> str:
    sub_html = f'<span class="dr-sub">{esc(sub)}</span>' if has_value(sub) else ""
    return f'<div class="dr-stack"><span>{esc(main)}</span>{sub_html}</div>'


# -------------------------------------------------------------- 컴포넌트
def render(markup: str) -> None:
    st.html(markup)


def render_trend_chart(points, metric_label: str, decimals: int = 3,
                       higher_is_better: bool = True) -> bool:
    """시즌 추세 차트를 화면에 그린다. 그렸으면 True.

    SVG는 st.html()에 넣으면 프론트엔드 정화(DOMPurify HTML 프로필)에서
    통째로 제거되므로, 제목·안내는 st.html()로, SVG는 st.image()로 나눠
    렌더링한다. 데이터가 없으면 안내 문구를 보여주고 False.
    """
    from . import charts

    result = charts.trend_chart_parts(
        points, metric_label, decimals=decimals,
        higher_is_better=higher_is_better)
    if result is None:
        st.info("표시할 시즌 기록이 없어 추세 차트를 그릴 수 없습니다.")
        return False
    head, svg, note = result
    render(head)
    # SVG 바이트를 그대로 주면 PIL이 읽지 못하므로 데이터 URI로 넘긴다.
    import base64
    uri = "data:image/svg+xml;base64," + base64.b64encode(
        svg.encode("utf-8")).decode("ascii")
    st.image(uri, width="stretch")
    render(note)
    return True


def page_header(title: str, subtitle: str | None = None) -> None:
    """모든 상위 화면에서 공유하는 SaaS형 페이지 헤더."""
    sub = subtitle or "업무 현황과 관련 정보를 확인합니다."
    render(
        '<div class="dr-pagehead">'
        '<div class="dr-pagehead-copy">'
        '<div class="dr-eyebrow"><span class="dr-eyebrow-dot"></span> AGENCY WORKSPACE</div>'
        f'<h1>{esc(title)}</h1>'
        f'<p class="dr-page-subtitle">{esc(sub)}</p>'
        '</div>'
        f'<div class="dr-page-meta"><span class="dr-meta-dot"></span>'
        f'<span>오늘</span><b>{esc(today_label())}</b></div>'
        '</div>'
    )


def section_title(title: str, subtitle: str | None = None) -> None:
    sub = f'<p>{esc(subtitle)}</p>' if subtitle else ""
    render(f'<div class="dr-section"><h2>{esc(title)}</h2>{sub}</div>')


def kpi_row(cards: Iterable[dict]) -> None:
    """cards: {label, value, sub, icon, tone}"""
    items = "".join(
        f'<div class="dr-card dr-kpi"><div class="dr-kpi-head"><span class="dr-kpi-label">{esc(c["label"])}</span>'
        f'{icon(c["icon"], "dr-tone-" + c.get("tone", "info"))}</div>'
        f'<div class="dr-kpi-body"><span class="dr-kpi-num">{esc(c["value"])}</span>'
        f'<span class="dr-kpi-sub dr-tone-{c.get("tone", "info")}">{esc(c.get("sub"))}</span></div></div>'
        for c in cards)
    render(f'<div class="dr-kpi-grid">{items}</div>')


def card(title: str, body_html: str, subtitle: str | None = None) -> None:
    sub = f'<p class="dr-card-sub">{esc(subtitle)}</p>' if subtitle else ""
    render(f'<div class="dr-card"><div class="dr-card-head"><h3>{esc(title)}</h3>{sub}</div>{body_html}</div>')


def info_grid(items: list[tuple[str, str]]) -> str:
    """(라벨, 값 HTML) 목록 -> 정의 목록 HTML. 값은 이미 이스케이프된 HTML이어야 한다."""
    return "".join(f'<div class="dr-kv"><span class="dr-k">{esc(k)}</span><span class="dr-v">{v}</span></div>'
                   for k, v in items)


def bar_rows(rows: list[tuple[str, int, str]], total: int) -> str:
    """(라벨, 건수, 톤) -> 가로 막대 목록 HTML."""
    out = []
    for label, count, tone in rows:
        pct = (count / total * 100) if total else 0
        out.append(f'<div class="dr-bar-row"><div class="dr-bar-top"><span>{esc(label)}</span>'
                   f'<span class="dr-num">{count}건 ({pct:.1f}%)</span></div>'
                   f'<div class="dr-bar"><div class="dr-bar-fill dr-fill-{tone}" style="width:{pct:.1f}%"></div></div></div>')
    return "".join(out)



def table(rows: list[dict], columns: list[tuple[str, str | Callable[[dict], str]]],
          empty: str = "표시할 데이터가 없습니다.") -> None:
    """columns: (헤더, 키 또는 row->HTML 함수). 키를 주면 값이 이스케이프되어 출력된다."""
    if not rows:
        render(f'<div class="dr-card dr-empty">{esc(empty)}</div>')
        return
    head = "".join(f"<th>{esc(h)}</th>" for h, _ in columns)
    body = []
    for row in rows:
        cells = "".join(f"<td>{fn(row) if callable(fn) else (esc(row.get(fn)) or '-')}</td>" for _, fn in columns)
        body.append(f"<tr>{cells}</tr>")
    render(f'<div class="dr-card dr-tablewrap"><table class="dr-table"><thead><tr>{head}</tr></thead>'
           f'<tbody>{"".join(body)}</tbody></table></div>')


def records(df: pd.DataFrame) -> list[dict]:
    return df.astype(object).where(df.notna(), None).to_dict("records")


_STATUS_COLUMNS = {"상태", "진행 상태", "계약 상태", "관리 상태", "인증 상태", "협상 상태", "업무 상태"}
_DATE_HINTS = ("날짜", "제안일", "시작일", "종료일", "취득일", "만료일", "예정일", "작성일", "확인일")
_MONEY_HINTS = ("금액", "연봉", "계약금", "보장", "희망", "최저선")
_STAT_3DP = {"AVG", "OBP", "SLG", "OPS", "ERA", "WHIP"}


def _fmt_cell(column: str, value, row: dict) -> tuple[str, str]:
    """표 셀 표시 형식 통일 (v1.0.3): 상태 배지, 금액 단위, 날짜, 숫자 쉼표."""
    if not has_value(value):
        return "-", "dr-td-center"
    text = str(value)
    if column in _STATUS_COLUMNS:
        return status_badge(text), "dr-td-center"
    if any(h in column for h in _DATE_HINTS) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", text[:10]):
        return f'<span class="dr-num">{esc(fmt_date(text[:10]))}</span>', "dr-td-center"
    if any(h in column for h in _MONEY_HINTS):
        currency = row.get("통화") or row.get("currency")
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            return f'<span class="dr-num dr-money">{esc(fmt_money(value, currency))}</span>', "dr-td-num"
        return f'<span class="dr-num dr-money">{esc(text)}</span>', "dr-td-num"
    if isinstance(value, bool):
        return esc(text), "dr-td-center"
    if isinstance(value, (int, float)):
        if column in _STAT_3DP:
            return f'<span class="dr-num">{float(value):.3f}</span>', "dr-td-num"
        if float(value).is_integer():
            return f'<span class="dr-num">{int(value):,}</span>', "dr-td-num"
        return f'<span class="dr-num">{float(value):,.2f}</span>'.rstrip("0").rstrip(".") + "</span>", "dr-td-num"
    return esc(text), ""


def df_table(df: pd.DataFrame, empty: str = "표시할 데이터가 없습니다.") -> None:
    """DataFrame을 공통 디자인 표로 렌더링한다 (st.dataframe 대체, v1.0.3).

    통화 열이 있으면 금액 열에 통화 단위를 붙여 표시하고 통화 열은 숨긴다.
    """
    if df is None or df.empty:
        render(f'<div class="dr-card dr-empty">{esc(empty)}</div>')
        return
    columns = [c for c in df.columns if c not in ("통화", "currency")]
    head = "".join(f"<th>{esc(c)}</th>" for c in columns)
    body = []
    for row in records(df):
        cells = []
        for col in columns:
            html_cell, cls = _fmt_cell(str(col), row.get(col), row)
            cells.append(f'<td class="{cls}">{html_cell}</td>' if cls else f"<td>{html_cell}</td>")
        body.append(f"<tr>{''.join(cells)}</tr>")
    render(f'<div class="dr-card dr-tablewrap"><table class="dr-table"><thead><tr>{head}</tr></thead>'
           f'<tbody>{"".join(body)}</tbody></table></div>')


def feed_item(ico: str, title: str, desc: str | None, meta: str, sub: str | None = None) -> str:
    desc_html = f'<p class="dr-feed-desc">{esc(desc)}</p>' if has_value(desc) else ""
    sub_html = f'<span class="dr-sub">{esc(sub)}</span>' if has_value(sub) else ""
    return (f'<div class="dr-feed-item">{icon(ico, "dr-feed-ico")}<div class="dr-feed-main">'
            f'<span class="dr-strong">{esc(title)}</span>{desc_html}</div>'
            f'<div class="dr-feed-meta"><span class="dr-num">{esc(meta)}</span>{sub_html}</div></div>')



# ------------------------------------------------- v0.9.2 혼합 디자인 컴포넌트
def stat_strip(stats: list[tuple[str, str]]) -> str:
    """(값, 라벨) 목록 -> 카드 안 핵심 성적 띠. 값이 있는 항목만 넘긴다."""
    if not stats:
        return ""
    items = "".join(
        f'<div class="dr-stat"><b>{esc(value)}</b><span>{esc(label)}</span></div>'
        for value, label in stats
    )
    return f'<div class="dr-stats">{items}</div>'


def player_card_grid(cards: list[dict]) -> None:
    """A안 선수 카드 그리드. cards: name/portrait_key/meta/stats/status/agent."""
    if not cards:
        render('<div class="dr-card dr-empty">표시할 선수가 없습니다.</div>')
        return
    items = []
    for c in cards:
        agent = f'<span class="dr-pcard-agent">담당 {esc(c["agent"])}</span>' if has_value(c.get("agent")) else "<span></span>"
        items.append(
            '<div class="dr-pcard">'
            f'<div class="dr-pcard-av">{avatar(c["name"], c.get("portrait_key"))}</div>'
            f'<div class="dr-pcard-name">{esc(c["name"])}</div>'
            f'<div class="dr-pcard-meta">{esc(c.get("meta"))}</div>'
            f'{stat_strip(c.get("stats") or [])}'
            f'<div class="dr-pcard-foot">{player_status_badge(c.get("status"))}{agent}</div>'
            '</div>'
        )
    render(f'<div class="dr-pgrid">{"".join(items)}</div>')


def deal_card(name, portrait_key, sub, amount, cond=None, next_action=None, tone="gold") -> str:
    """B안 협상 보드 카드 한 장."""
    cond_html = f'<div class="dr-deal-cond">{esc(cond)}</div>' if has_value(cond) else ""
    next_html = f'<div class="dr-deal-next">다음: {esc(next_action)}</div>' if has_value(next_action) else ""
    amount_html = f'<div class="dr-deal-amt">{esc(amount)}</div>' if has_value(amount) else ""
    return (
        f'<div class="dr-deal dr-deal-{tone}">'
        f'<div class="dr-deal-who">{avatar(name, portrait_key)}'
        f'<div><b>{esc(name)}</b><span>{esc(sub)}</span></div></div>'
        f'{amount_html}{cond_html}{next_html}</div>'
    )


def negotiation_board(columns: list[tuple[str, list[str]]]) -> None:
    """B안 단계별 보드. columns: (열 제목, deal_card HTML 목록)."""
    cols = []
    for title, cards in columns:
        body = "".join(cards) if cards else '<div class="dr-board-empty">해당 단계의 협상이 없습니다.</div>'
        cols.append(
            f'<div class="dr-board-col"><h3>{esc(title)} <span>{len(cards)}건</span></h3>{body}</div>'
        )
    render(f'<div class="dr-board">{"".join(cols)}</div>')


def week_strip(days: list[dict]) -> None:
    """이번 주 달력 띠. days: weekday/day/is_today/has_due."""
    cells = []
    for d in days:
        cls = "dr-week-day dr-week-today" if d.get("is_today") else "dr-week-day"
        label = f"오늘 · {d['weekday']}" if d.get("is_today") else d["weekday"]
        dot = '<div class="dr-week-dot"></div>' if d.get("has_due") else ""
        cells.append(f'<div class="{cls}"><span>{esc(label)}</span><b>{esc(d["day"])}</b>{dot}</div>')
    render(f'<div class="dr-week">{"".join(cells)}</div>')


def task_card(title, meta, badge_html, agent_name=None, agent_portrait_key=None, tone="gold") -> str:
    """업무 보드 카드 한 장."""
    who = ""
    if has_value(agent_name):
        who = (f'<span class="dr-task-who">{agent_avatar(agent_name, agent_portrait_key)}'
               f'{esc(agent_name)}</span>')
    meta_html = f'<div class="dr-task-meta">{esc(meta)}</div>' if has_value(meta) else ""
    return (
        f'<div class="dr-task dr-task-{tone}"><b>{esc(title)}</b>{meta_html}'
        f'<div class="dr-task-foot">{badge_html}{who}</div></div>'
    )


def task_board(columns: list[tuple[str, list[str]]]) -> None:
    """업무 세 열 보드. columns: (열 제목, task_card HTML 목록)."""
    cols = []
    for title, cards in columns:
        body = "".join(cards) if cards else '<div class="dr-board-empty">해당 업무가 없습니다.</div>'
        cols.append(f'<div class="dr-board-col"><h3>{esc(title)} <span>{len(cards)}건</span></h3>{body}</div>')
    render(f'<div class="dr-board">{"".join(cols)}</div>')


def hero_header(name, portrait_key, sub, verdict=None, verdict_sub=None, badge_html="") -> None:
    """C안/mixed 선수 히어로 헤더: 네이비 배경, 사진, 해석 한 줄."""
    verdict_html = ""
    if has_value(verdict):
        sub_html = f'<span>{esc(verdict_sub)}</span>' if has_value(verdict_sub) else ""
        verdict_html = f'<div class="dr-hero-verdict"><b>{esc(verdict)}</b>{sub_html}</div>'
    render(
        '<div class="dr-hero">'
        f'<div class="dr-hero-av">{avatar(name, portrait_key)}</div>'
        f'<div class="dr-hero-copy"><h2>{esc(name)} {badge_html}</h2><p>{esc(sub)}</p></div>'
        f'{verdict_html}</div>'
    )


# ------------------------------------------- 에이전트 상세 프로필 (시안 C)
def agent_profile_stats(player_count: int, open_negotiation_count: int,
                        work: dict) -> list[tuple[str, int]]:
    """히어로 요약 숫자 4개. 모두 호출자가 실제 데이터로 계산한 값만 넘긴다."""
    return [
        ("담당 선수", int(player_count)),
        ("진행·보류 협상", int(open_negotiation_count)),
        ("미완료 업무", int(work.get("open", 0))),
        ("기한 지남", int(work.get("overdue", 0))),
    ]


def agent_hero_header(name, portrait_key, badge_html, meta, sub_meta,
                      stats: list[tuple[str, int]]) -> None:
    """시안 C 히어로: 네이비 그라데이션, 큰 원형 사진, 금색 요약 숫자, 실밥 점선."""
    stat_html = "".join(
        f'<div class="dr-agent-stat"><b>{esc(value)}</b><span>{esc(label)}</span></div>'
        for label, value in stats)
    sub_html = f'<p class="dr-agent-hero-sub">{esc(sub_meta)}</p>' if has_value(sub_meta) else ""
    render(
        '<div class="dr-agent-hero">'
        f'<div class="dr-agent-hero-av">{agent_avatar(name, portrait_key)}</div>'
        f'<div class="dr-agent-hero-copy"><h2>{esc(name)} {badge_html}</h2>'
        f'<p>{esc(meta)}</p>{sub_html}</div>'
        f'<div class="dr-agent-stats">{stat_html}</div></div>'
    )


def profile_card(title: str, body_html: str, subtitle: str | None = None) -> None:
    """시안 C 2열 배치용 카드. body_html은 이미 이스케이프된 HTML이어야 한다."""
    sub = f'<p class="dr-card-sub">{esc(subtitle)}</p>' if subtitle else ""
    render(f'<div class="dr-card dr-profile-card"><div class="dr-card-head">'
           f'<h3>{esc(title)}</h3>{sub}</div>{body_html}</div>')


def profile_row(avatar_html: str, title, meta, badge_html: str = "") -> str:
    """카드 안 한 줄: 사진/이니셜, 제목, 부가 정보, 오른쪽 상태 배지."""
    meta_html = f'<div class="dr-profile-meta">{esc(meta)}</div>' if has_value(meta) else ""
    return (f'<div class="dr-profile-row">{avatar_html}'
            f'<div class="dr-profile-main"><b>{esc(title)}</b>{meta_html}</div>'
            f'<span class="dr-profile-badge">{badge_html}</span></div>')


def profile_empty(message: str) -> str:
    """카드 안 빈 안내. 다음 행동을 함께 적어 호출한다."""
    return f'<div class="dr-profile-empty">{esc(message)}</div>'


def work_bar_rows(work: dict) -> str:
    """업무 처리 현황 막대. 전체 업무를 분모로 실제 건수 비율을 그린다.

    기한 지남은 미완료의 일부이므로 세 막대의 합은 100%를 넘을 수 있다.
    """
    total = int(work.get("total", 0))
    return bar_rows([
        ("완료", int(work.get("completed", 0)), "info"),
        ("미완료", int(work.get("open", 0)), "warning"),
        ("기한 지남", int(work.get("overdue", 0)), "danger"),
    ], total)


def activity_timeline(items: list[dict]) -> str:
    """금색 실밥 점선 타임라인. items: title/meta/desc."""
    rows = []
    for item in items:
        desc_html = (f'<div class="dr-timeline-desc">{esc(item.get("desc"))}</div>'
                     if has_value(item.get("desc")) else "")
        rows.append(
            f'<div class="dr-timeline-item"><b>{esc(item.get("title"))}</b>'
            f'<div class="dr-profile-meta">{esc(item.get("meta"))}</div>{desc_html}</div>')
    return f'<div class="dr-timeline">{"".join(rows)}</div>'


def player_contract_badge(contract_rows: list[dict], agency_status,
                          today: date | None = None) -> tuple[str, str]:
    """담당 선수 카드 배지: 만료 임박 체결 계약이 있으면 그 사실을 먼저 보여준다."""
    from .constants import CONTRACT_ACTIVE, EXPIRING_DAYS
    today = today or date.today()
    active = [r for r in contract_rows if r.get("contract_status") == CONTRACT_ACTIVE]
    for row in active:
        end = row.get("end_date")
        if has_value(end) and today.isoformat() <= str(end) <= (
                today + timedelta(days=EXPIRING_DAYS)).isoformat():
            return ("계약 만료 주의", "warning")
    if active:
        return ("계약 체결", "success")
    if contract_rows:
        status = contract_rows[0].get("contract_status")
        return (str(status), CONTRACT_TONES.get(status, "neutral"))
    return (str(agency_status or "관리 상태 미등록"),
            PLAYER_STATUS_TONES.get(agency_status, "neutral"))


# ------------------------------------------- 대시보드 제안 카드 (시안 A)
def attention_cards(cards: list[dict]) -> None:
    """시안 A "오늘 확인할 것" 3칸 카드.

    cards: label/tone(red|navy|gold)/count/headline/meta.
    건수와 대표 업무는 호출자가 실제 업무 데이터로 계산해 넘긴다.
    """
    cells = []
    for c in cards:
        tone = c.get("tone") if c.get("tone") in ("red", "navy", "gold") else "gold"
        cells.append(
            f'<div class="dr-attn dr-attn-{tone}">'
            f'<span class="dr-attn-pill dr-attn-pill-{tone}">{esc(c.get("label"))}</span>'
            f'<div class="dr-attn-num">{esc(c.get("count"))}건</div>'
            f'<b class="dr-attn-head">{esc(c.get("headline"))}</b>'
            f'<div class="dr-attn-meta">{esc(c.get("meta"))}</div></div>')
    render(f'<div class="dr-attn-grid">{"".join(cells)}</div>')


def suggestion_card(headline, meta, badge_html: str = "",
                    player_name=None, portrait_key=None) -> str:
    """시안 A 시스템 제안 카드: 금색 왼쪽 띠, 아바타, 이유 문장이 가장 크게.

    승인/무시 버튼은 Streamlit 위젯이라 카드 HTML 밖에 오른쪽 열로 붙인다.
    """
    badge = f'<span class="dr-sug-badge">{badge_html}</span>' if badge_html else ""
    meta_html = f'<div class="dr-sug-meta">{esc(meta)}</div>' if has_value(meta) else ""
    return (
        '<div class="dr-sug">'
        f'<div class="dr-sug-av">{avatar(player_name, portrait_key)}</div>'
        f'<div class="dr-sug-main"><div class="dr-sug-reason">{esc(headline)}</div>'
        f'{meta_html}</div>{badge}</div>')


def compare_bars(items: list[dict]) -> str:
    """C안 리그 평균 비교 막대.

    items: label/player_text/average_text/player_pct/average_pct/favorable.
    pct는 실제 계산된 값의 상대 위치(0~100)만 넘긴다.
    """
    rows = []
    for item in items:
        cls = "dr-cbar-gold" if item.get("favorable") else "dr-cbar-navy"
        rows.append(
            '<div class="dr-cbar-row">'
            f'<div class="dr-cbar-top"><b>{esc(item["label"])} {esc(item["player_text"])}</b>'
            f'<span>리그 평균 {esc(item["average_text"])}</span></div>'
            f'<div class="dr-cbar"><i class="{cls}" style="width:{max(0.0, min(100.0, float(item["player_pct"]))):.1f}%"></i>'
            f'<em style="left:{max(0.0, min(100.0, float(item["average_pct"]))):.1f}%"></em></div></div>'
        )
    return "".join(rows)


def point_list(items: list[tuple[str, str, str | None]]) -> str:
    """강점/살펴볼 부분 점 목록. items: (tone, 제목, 설명)."""
    rows = []
    for tone, title, desc in items:
        desc_html = f'<br><span>{esc(desc)}</span>' if has_value(desc) else ""
        rows.append(
            f'<div class="dr-point"><div class="dr-point-dot dr-point-{tone}"></div>'
            f'<div><b>{esc(title)}</b>{desc_html}</div></div>'
        )
    return "".join(rows)


def safe_page_link(page: str, label: str, icon: str | None = None) -> None:
    """내비게이션에 등록된 실제 앱에서는 이동 링크를, 단독 실행에서는 안내 문구를 보여준다."""
    try:
        st.page_link(page, label=label, icon=icon)
    except Exception:
        st.caption(label)


def apply_theme() -> None:
    """전역 CSS 주입. app.py에서 매 실행마다 한 번 호출한다."""
    st.html(f"<style>{CSS}</style>")


# --------------------------------------------------------------------- CSS
CSS = """
@import url('https://fonts.googleapis.com/css2?family=DM+Sans:wght@400;500;600;700;800&family=Noto+Sans+KR:wght@400;500;600;700&family=Source+Code+Pro:wght@600;700&display=swap');

:root {
  color-scheme: light;
  --dr-brand:#22355E;
  --dr-brand-strong:#1B2A4A;
  --dr-brand-soft:#E8EDF5;
  --dr-navy:#22355E;
  --dr-ink:#26314A;
  --dr-muted:#666B78;
  --dr-line:#E5DCC8;
  --dr-canvas:#FBF8F1;
  --dr-surface:#FFFFFF;
  --dr-green:#1E7A46;
  --dr-amber:#A85B32;
  --dr-red:#C0392B;
  --head:'DM Sans','Noto Sans KR','Malgun Gothic',sans-serif;
  --body:'Noto Sans KR','DM Sans','Malgun Gothic',sans-serif;
  --num:'Source Code Pro','Noto Sans KR','Malgun Gothic',monospace;
  /* Stitch 디자인 토큰 (v0.9.3 병합): 8px 여백 단위, 반경, 그림자 */
  --dr-space-1:8px; --dr-space-2:16px; --dr-space-3:24px; --dr-space-4:32px;
  --dr-radius-sm:8px; --dr-radius-md:12px; --dr-radius-lg:16px; --dr-radius-full:9999px;
  --dr-shadow-card:0 1px 3px rgba(38,49,74,.05);
  --dr-clay:#A85B32;
  --dr-clay-soft:#F7E9DE;
  --dr-field:#E8EDF5;
  /* 혼합 팔레트 (v1.0.2): 클래식 볼파크(딥 그린·빨간 실밥) × 빈티지 유니폼(크림·클레이·네이비) */
  --dr-gold:#C0392B;
  --dr-gold-deep:#8E2418;
  --dr-gold-soft:#FDECEA;
  --dr-grass:#1E7A46;
  --dr-grass-deep:#14532D;
  --dr-grass-soft:#E3F2E7;
  --dr-dirt:#A85B32;
  --dr-dirt-deep:#7A3E1D;
  --dr-dirt-soft:#F7E9DE;
  --dr-stitch:2px dashed rgba(192,57,43,.55);
}

/* Base workspace */
.stApp, [data-testid="stAppViewContainer"] {
  background:var(--dr-canvas); color:var(--dr-ink); font-family:var(--body); font-size:16.5px;
}
.stApp p, .stApp label, .stApp li, .stApp input, .stApp textarea, .stApp button,
.stApp [data-baseweb="select"], .stApp [data-testid="stMarkdownContainer"] {
  font-family:var(--body);
}
.stApp h1, .stApp h2, .stApp h3, .stApp h4 {
  font-family:var(--head); color:var(--dr-navy); letter-spacing:-.035em;
}
header[data-testid="stHeader"] { background:transparent; }
[data-testid="stDeployButton"], #MainMenu { display:none; }
.stMainBlockContainer, .block-container {
  max-width:1500px; padding:32px 32px 64px;
}
[data-testid="stHtml"]:has(> style:only-child) { display:none; }
.stApp [data-testid="stCaptionContainer"] { color:var(--dr-muted); }
.stApp [data-testid="stMarkdownContainer"] p { line-height:1.65; }

/* Sidebar - light enterprise navigation with field-green accents */
[data-testid="stSidebar"] {
  background:linear-gradient(180deg,#0C2B1E,#123B2A); border-right:1px solid #0C2B1E;
}
[data-testid="stSidebar"] > div:first-child { background:transparent; }
[data-testid="stSidebar"][aria-expanded="true"] {
  min-width:260px !important; max-width:260px !important; width:260px !important;
}
[data-testid="stSidebarContent"] { display:flex; flex-direction:column; min-height:100%; }
[data-testid="stSidebarHeader"] { order:0; }
[data-testid="stSidebarNav"] { order:3; padding:8px 12px 18px; }
[data-testid="stSidebarNav"] ul { gap:5px; }
[data-testid="stSidebarUserContent"], [data-testid="stSidebarUserContent"] > div,
[data-testid="stSidebarUserContent"] [data-testid="stVerticalBlock"] { display:contents; }
[data-testid="stSidebarContent"] [data-testid="stElementContainer"]:has(.dr-brand) {
  order:1; padding:4px 18px 0;
}
[data-testid="stSidebarContent"] [data-testid="stElementContainer"]:has(.dr-side-section) {
  order:2; padding:18px 24px 4px;
}
[data-testid="stSidebarContent"] [data-testid="stElementContainer"]:has(.dr-side-foot) {
  order:4; margin-top:auto; padding:16px 22px 22px;
}
[data-testid="stSidebarNavLink"] {
  display:flex; align-items:center; gap:10px; padding:11px 13px; margin:2px 0;
  border-radius:11px; color:#C9D8CE; font-size:15.5px; font-weight:600;
  transition:background .15s ease,color .15s ease,transform .15s ease;
}
[data-testid="stSidebarNavLink"] > span:last-child {
  font-family:var(--body); font-size:15.5px; font-weight:600;
}
[data-testid="stSidebarNavLink"]:hover { background:rgba(243,237,224,.10); color:#FFFFFF; }
[data-testid="stSidebarNavLink"][aria-current="page"] {
  color:#FFFFFF; background:rgba(243,237,224,.14);
  box-shadow:inset 3px 0 0 var(--dr-gold);
}
[data-testid="stSidebarNavLink"][aria-current="page"] span { color:#FFFFFF; }
.dr-brand {
  display:flex; align-items:center; gap:16px; padding:14px 4px 22px;
  border-bottom:2px dashed rgba(224,122,95,.65); margin-bottom:2px;
}
.dr-brand-mark {
  width:34px; height:34px; flex:0 0 34px; margin-left:4px;
  background:transparent; border:2px solid #E07A5F; transform:rotate(45deg); border-radius:6px;
  box-shadow:none;
  display:flex; align-items:center; justify-content:center; position:relative;
}
.dr-brand-mark::before {
  content:""; width:14px; height:14px; border:2px solid rgba(255,255,255,.0);
  transform:rotate(45deg); border-radius:2px;
}
.dr-brand-mark::after {
  content:""; position:absolute; width:5px; height:5px; border-radius:50%; background:#E07A5F;
  box-shadow:0 0 0 2px rgba(243,237,224,.18);
}
.dr-brand-name {
  font-family:var(--head); font-weight:800; font-size:23px;
  color:#FFFFFF; line-height:1.15; letter-spacing:.12em;
}
.dr-brand-sub {
  margin-top:5px; font-size:11px; font-weight:700; letter-spacing:.18em;
  color:#E8A18C; line-height:1.5;
}
.dr-brand-sub2 {
  font-size:11px; font-weight:600; letter-spacing:.18em;
  color:#A9BFAE; line-height:1.5;
}
.dr-side-section {
  color:#93AC99; font-size:11.5px; font-weight:800; letter-spacing:.16em;
  text-transform:uppercase;
}
.dr-side-foot {
  border-top:1px solid rgba(243,237,224,.16); padding-top:14px; color:#A9BFAE;
  font-size:12.5px; line-height:1.6;
}
.dr-side-foot b { display:block; color:#E8A18C; font-size:12.5px; font-weight:700; margin-top:3px; }

/* Page heading */
.dr-pagehead {
  display:flex; align-items:flex-end; justify-content:space-between; gap:20px;
  padding:2px 0 24px; margin:0 0 22px; border-bottom:1px solid var(--dr-line);
}
.dr-pagehead-copy { min-width:0; }
.dr-eyebrow {
  display:flex; align-items:center; gap:7px; margin-bottom:8px;
  color:#8A8A7C; font-size:10.5px; font-weight:800; letter-spacing:.16em;
}
.dr-eyebrow-dot { width:6px; height:6px; border-radius:50%; background:var(--dr-brand); }
.dr-pagehead h1 {
  margin:0; padding:0; color:var(--dr-navy); font-size:31px;
  font-weight:800; letter-spacing:-.055em; line-height:1.2;
}
.dr-page-subtitle { margin:7px 0 0; color:var(--dr-muted); font-size:15px; line-height:1.55; }
.dr-page-meta {
  display:flex; align-items:center; gap:8px; flex:0 0 auto;
  padding:8px 12px; border:1px solid var(--dr-line); border-radius:10px;
  background:#FFFFFF; color:#8A8A7C; font-size:12.5px;
}
.dr-page-meta b { color:#4A5468; font-weight:700; font-variant-numeric:tabular-nums; }
.dr-meta-dot { width:7px; height:7px; border-radius:50%; background:#2E8A54; box-shadow:0 0 0 3px #EAF3EC; }
.dr-divider { color:var(--dr-line); }
.dr-date { color:var(--dr-muted); font-size:14px; font-variant-numeric:tabular-nums; }
.dr-section { margin:24px 0 12px; }
.dr-section h2 { color:var(--dr-navy); font-size:18.5px; font-weight:800; margin:0; padding:0; }
.dr-section p { margin:5px 0 0; color:var(--dr-muted); font-size:14px; line-height:1.5; }

/* Cards & custom panels */
.dr-card {
  box-sizing:border-box; background:var(--dr-surface); border:1px solid var(--dr-line);
  border-radius:15px; padding:20px 22px;
  box-shadow:0 2px 7px rgba(34,54,39,.035);
  color:var(--dr-ink); font-family:var(--body); font-size:15px;
}
.dr-card-head { margin-bottom:15px; }
.dr-card-head h3 { margin:0; padding:0; color:var(--dr-navy); font-family:var(--head); font-size:16px; font-weight:800; }
.dr-card-sub { margin:5px 0 0; color:var(--dr-muted); font-size:12.5px; }
.dr-empty { color:var(--dr-muted); text-align:center; padding:34px 24px; font-size:15px; }
.dr-kpi-grid { display:grid; grid-template-columns:repeat(4,minmax(0,1fr)); gap:14px; }
.dr-kpi { display:flex; flex-direction:column; gap:12px; min-height:112px; }
.dr-kpi-head { display:flex; align-items:center; justify-content:space-between; }
.dr-kpi-label { color:#8A8A7C; font-size:12.5px; font-weight:700; }
.dr-kpi-body { display:flex; align-items:baseline; justify-content:space-between; gap:8px; }
.dr-kpi-num { color:var(--dr-navy); font-family:var(--num); font-size:34px; font-weight:800; letter-spacing:-.055em; line-height:1.1; font-variant-numeric:tabular-nums; }
.dr-kpi-sub { font-size:12.5px; text-align:right; }
.dr-tone-info { color:var(--dr-brand); } .dr-tone-success { color:var(--dr-green); }
.dr-tone-warning { color:var(--dr-amber); } .dr-tone-muted { color:var(--dr-muted); }

/* Icons & status badges */
.dr-ico {
  font-family:'Material Symbols Rounded','Material Symbols Outlined'; font-weight:400;
  font-style:normal; font-size:22.5px; line-height:1; letter-spacing:normal;
  text-transform:none; white-space:nowrap; font-feature-settings:'liga';
}
.dr-badge {
  display:inline-flex; align-items:center; padding:3px 9px; border-radius:999px;
  font-size:12px; font-weight:700; white-space:nowrap; line-height:17px;
}
.dr-neutral { background:#F3EDE0; color:#333E52; }
.dr-info { background:#E8EDF5; color:#22355E; }
.dr-warning { background:#F7E9DE; color:#7A3E1D; }
.dr-success { background:#DCFCE7; color:#14532D; }
.dr-danger { background:#FDECEA; color:#8E2418; }
.dr-muted { background:#F3EDE0; color:#333E52; }

/* Tables */
.dr-tablewrap { padding:0; overflow-x:auto; }
.dr-table { width:100%; border-collapse:separate; border-spacing:0; font-size:14.5px; }
.dr-table th {
  padding:13px 16px; text-align:left; white-space:nowrap; background:#FBF8F1;
  border-bottom:1px solid var(--dr-line); color:#8A8A7C; font-size:11.5px;
  font-weight:800; letter-spacing:.055em;
}
.dr-table td { padding:13px 16px; border-bottom:1px solid #F3EFE3; color:#333E52; vertical-align:middle; }
.dr-table tbody tr:last-child td { border-bottom:0; }
.dr-table tbody tr { transition:background .12s ease; }
.dr-table tbody tr:hover { background:#FBF8F1; }
.dr-num { font-family:var(--num); font-variant-numeric:tabular-nums; }
.dr-mono { font-family:var(--num); font-variant-numeric:tabular-nums; font-size:12.5px; font-weight:600; color:var(--dr-muted); }
.dr-strong { color:#26314A; font-weight:700; }
.dr-sub { display:block; color:#8A8A7C; font-size:12px; font-weight:500; margin-top:2px; }
.dr-stack { display:flex; flex-direction:column; }
.dr-player { display:flex; align-items:center; gap:10px; }
.dr-player-text { display:flex; flex-direction:column; }
.dr-avatar {
  width:34px; height:34px; flex:0 0 34px; border-radius:11px;
  display:inline-flex; align-items:center; justify-content:center;
  background:#EAF3EC; color:#1E7A46; font-size:15px; font-weight:800;
}
.dr-avatar-photo { display:block; object-fit:cover; object-position:50% 15%; border:1px solid var(--dr-line); box-sizing:border-box; }
.dr-clamp {
  max-width:360px; display:-webkit-box; -webkit-line-clamp:2; -webkit-box-orient:vertical;
  overflow:hidden; color:var(--dr-muted); font-size:13px;
}

/* Bars, pipeline and feed */
.dr-bar-row { margin-bottom:15px; }
.dr-bar-top { display:flex; justify-content:space-between; gap:12px; margin-bottom:7px; color:#4A5468; font-size:13px; }
.dr-bar { height:7px; background:#F3EFE3; border-radius:999px; overflow:hidden; }
.dr-bar-fill { height:100%; border-radius:999px; }
.dr-fill-success { background:#2E8A54; } .dr-fill-info { background:var(--dr-brand); }
.dr-fill-muted { background:#B4B8C2; } .dr-fill-danger { background:var(--dr-red); }
.dr-fill-warning { background:#A85B32; }
.dr-callout {
  display:flex; align-items:center; gap:10px; margin-top:8px; padding:12px 14px;
  border:1px solid #EBC9AE; border-radius:11px; background:#FBF3E4;
  color:#7A3E1D; font-size:14px; font-weight:600;
}
.dr-callout .dr-ico { font-size:21.5px; }
.dr-pipeline { display:grid; grid-template-columns:repeat(7,minmax(0,1fr)); gap:9px; }
.dr-stage {
  display:flex; flex-direction:column; gap:4px; padding:13px 12px;
  border:1px solid var(--dr-line); border-radius:12px; background:#FBF8F1;
}
.dr-stage-step { color:#7A8CA8; font-size:10.5px; font-weight:800; }
.dr-stage-num { color:var(--dr-navy); font-family:var(--head); font-size:27px; font-weight:800; line-height:1.15; font-variant-numeric:tabular-nums; }
.dr-stage-name { color:#666B78; font-size:11.5px; font-weight:700; white-space:nowrap; }
.dr-stage-info { background:#EAF3EC; border-color:#DDE8DC; }
.dr-stage-warning { background:#FBF3E4; border-color:#EFDCC8; }
.dr-stage-success { background:#EAF3EC; border-color:#D9EADC; }
.dr-stage-success .dr-stage-num { color:var(--dr-green); }
.dr-stage-muted { background:#FBF8F1; }
.dr-feed-item { display:flex; gap:12px; align-items:flex-start; padding:13px 0; border-bottom:1px solid #F3EFE3; }
.dr-feed-item:last-child { border-bottom:0; padding-bottom:0; }
.dr-feed-item:first-child { padding-top:0; }
.dr-feed-ico {
  width:34px; height:34px; flex:0 0 34px; border-radius:11px;
  display:inline-flex; align-items:center; justify-content:center;
  background:#EAF3EC; color:#1E7A46; font-size:20.5px;
}
.dr-feed-main { flex:1; min-width:0; }
.dr-feed-desc { margin:4px 0 0; color:#8A8A7C; font-size:13px; white-space:pre-line; line-height:1.55; }
.dr-feed-meta { color:#8A8A7C; text-align:right; font-size:12px; white-space:nowrap; }
.dr-empty-inline { color:var(--dr-muted); font-size:13px; padding:8px 0; }

/* Profile, key/value and timeline */
.dr-kv { display:flex; justify-content:space-between; gap:16px; padding:10px 0; border-bottom:1px solid #F3EFE3; font-size:14px; }
.dr-kv:last-child { border-bottom:0; }
.dr-k { color:#8A8A7C; white-space:nowrap; }
.dr-v { color:#333E52; text-align:right; font-weight:700; white-space:pre-line; }
.dr-profile-head { display:flex; align-items:center; gap:16px; margin-bottom:16px; }
.dr-profile-head .dr-avatar { width:66px; height:66px; border-radius:17px; font-size:23.5px; }
.dr-profile-head h2 { margin:0; padding:0; font-size:23.5px; }
.dr-profile-head p { margin:4px 0 0; color:var(--dr-muted); font-size:14px; }
.dr-grid-2 { display:grid; grid-template-columns:repeat(2,minmax(0,1fr)); gap:16px; margin-bottom:16px; }
.dr-note { white-space:pre-line; font-size:14.5px; line-height:1.7; color:#4A5468; }
.dr-tl { border-left:2px solid #E5DCC8; margin-left:8px; padding-left:20px; position:relative; }
.dr-tl-head { display:flex; align-items:center; flex-wrap:wrap; gap:9px; font-size:13px; }
.dr-tl-dot { position:absolute; left:-8px; top:19px; width:14px; height:14px; border:3px solid var(--dr-brand); border-radius:50%; background:#FFFFFF; }
.dr-tl-body { margin:8px 0 0; white-space:pre-line; font-size:14px; line-height:1.6; }
.dr-tl-next { margin-top:10px; padding:9px 12px; border-radius:9px; background:#EAF3EC; color:#175C33; font-size:13px; }

/* Streamlit tabs */
.stApp [data-testid="stTabs"] { margin-top:6px; }
.stApp [data-testid="stTabs"] [data-baseweb="tab-list"] {
  display:flex; gap:5px; padding:5px; border:1px solid var(--dr-line);
  border-radius:12px; background:#F3EFE3; width:fit-content; max-width:100%;
}
.stApp [data-testid="stTabs"] button[role="tab"] {
  min-height:36px; padding:7px 15px; border-radius:9px;
  color:#666B78; font-family:var(--body); font-size:14px; font-weight:700;
  border:0; background:transparent;
}
.stApp [data-testid="stTabs"] button[role="tab"][aria-selected="true"] {
  color:#175C33; background:#FFFFFF; box-shadow:0 1px 4px rgba(34,63,43,.09);
}
.stApp [data-baseweb="tab-highlight"] { display:none; }
.stApp [data-baseweb="tab-border"] { display:none; }

/* Buttons, inputs, forms and data views */
.stApp button[kind="primary"], .stApp [data-testid^="stBaseButton-primary"] {
  background:var(--dr-brand); border:1px solid var(--dr-brand); border-radius:10px;
  color:#FFFFFF; font-size:14px; font-weight:700; transition:all .15s ease;
}
.stApp button[kind="primary"]:hover, .stApp [data-testid^="stBaseButton-primary"]:hover {
  background:var(--dr-brand-strong); border-color:var(--dr-brand-strong); color:#FFFFFF;
  box-shadow:0 4px 12px rgba(47,107,79,.18);
}
.stApp button[kind="secondary"], .stApp [data-testid^="stBaseButton-secondary"] {
  background:#FFFFFF; border:1px solid #E5DCC8; border-radius:10px;
  color:#4A5468; font-size:14px; font-weight:700;
}
.stApp button[kind="secondary"]:hover, .stApp [data-testid^="stBaseButton-secondary"]:hover {
  border-color:#B9CDBB; background:#FBF8F1; color:#175C33;
}
.stApp [data-baseweb="input"] > div, .stApp [data-baseweb="textarea"],
.stApp [data-baseweb="select"] > div, .stApp [data-testid="stDateInput"] [data-baseweb="input"],
.stApp [data-testid="stNumberInputContainer"] {
  border-radius:10px; background:#FFFFFF; border-color:#E5DCC8;
}
.stApp [data-baseweb="input"]:focus-within, .stApp [data-baseweb="textarea"]:focus-within,
.stApp [data-baseweb="select"] > div:focus-within {
  border-color:#6FA37E; box-shadow:0 0 0 3px rgba(47,107,79,.10);
}
.stApp [data-testid="stWidgetLabel"] p { color:#4A5468; font-size:13px; font-weight:700; }
.stApp [data-testid="stForm"] {
  padding:20px; border:1px solid var(--dr-line); border-radius:14px;
  background:#FFFFFF; box-shadow:0 2px 7px rgba(34,54,39,.035);
}
.stApp [data-testid="stExpander"] details {
  border:1px solid var(--dr-line); border-radius:12px; background:#FFFFFF;
}
.stApp [data-testid="stExpander"] summary { color:#4A5468; font-size:14px; font-weight:700; }
.stApp [data-testid="stAlert"] { border-radius:12px; border:1px solid var(--dr-line); }
.stApp [data-testid="stVerticalBlockBorderWrapper"] { border-radius:14px; border-color:var(--dr-line); background:#FFFFFF; }
.stApp [data-testid="stMetric"] {
  padding:17px 18px 16px; border:1px solid var(--dr-line); border-radius:14px;
  background:#FFFFFF; box-shadow:0 2px 7px rgba(34,54,39,.035);
}
.stApp [data-testid="stMetricLabel"] p { color:#8A8A7C; font-size:12.5px; font-weight:700; }
.stApp [data-testid="stMetricValue"] {
  color:var(--dr-navy); font-family:var(--head); font-size:32px; font-weight:800;
  letter-spacing:-.045em; font-variant-numeric:tabular-nums;
}
.stApp [data-testid="stDataFrame"], .stApp [data-testid="stTable"] {
  border:1px solid var(--dr-line); border-radius:12px; overflow:hidden; background:#FFFFFF;
}
.stApp [data-testid="stFileUploader"] section {
  border:1px dashed #D8CFBB; border-radius:12px; background:#FBF8F1;
}
.stApp hr { border-color:var(--dr-line); margin:1.25rem 0; }
.stApp [data-testid="stCaptionContainer"] p { color:#8A8A7C; font-size:12.5px; }
.stApp [data-testid="stNotification"] { border-radius:12px; }

/* Responsive */
@media (max-width:1100px) {
  .stMainBlockContainer, .block-container { padding:1.7rem 1.6rem 3rem; }
  .dr-pipeline { grid-template-columns:repeat(4,minmax(0,1fr)); }
  .dr-kpi-grid { grid-template-columns:repeat(2,minmax(0,1fr)); }
}
@media (max-width:700px) {
  .stMainBlockContainer, .block-container { padding:1.2rem 1rem 2.5rem; }
  .dr-pagehead { align-items:flex-start; flex-direction:column; padding-bottom:18px; gap:12px; }
  .dr-pagehead h1 { font-size:27px; }
  .dr-page-meta { align-self:flex-start; }
  .dr-grid-2 { grid-template-columns:1fr; }
  .dr-kpi-grid { grid-template-columns:1fr 1fr; gap:10px; }
  .dr-kpi { padding:15px; }
  .dr-kpi-num { font-size:29px; }
  .dr-pipeline { grid-template-columns:repeat(2,minmax(0,1fr)); }
  .stApp [data-testid="stTabs"] [data-baseweb="tab-list"] { width:100%; overflow-x:auto; }
  .stApp [data-testid="stTabs"] button[role="tab"] { white-space:nowrap; padding:7px 11px; }
}
/* v0.9.2 혼합 디자인: 선수 카드 / 협상 보드 / 분석 히어로 */
.dr-avatar { border-radius:50%; background:var(--dr-brand); color:var(--dr-clay); }
.dr-pgrid { display:grid; grid-template-columns:repeat(3,minmax(0,1fr)); gap:16px; }
.dr-pcard { background:var(--dr-surface); border:1px solid var(--dr-line); border-radius:16px; padding:22px; box-shadow:0 2px 7px rgba(38,49,74,.05); }
.dr-pcard:hover { border-color:var(--dr-clay); }
.dr-pcard-av .dr-avatar { width:64px; height:64px; font-size:24px; }
.dr-pcard-name { font-size:21px; font-weight:800; color:var(--dr-navy); margin:12px 0 2px; }
.dr-pcard-meta { color:var(--dr-muted); font-size:14.5px; }
.dr-stats { display:flex; gap:22px; margin:16px 0; padding:14px 0; border-top:1px solid #F1ECE0; border-bottom:1px solid #F1ECE0; }
.dr-stat b { display:block; font-size:20px; color:var(--dr-navy); font-variant-numeric:tabular-nums; }
.dr-stat span { color:#9AA0AE; font-size:12.5px; }
.dr-pcard-foot { display:flex; justify-content:space-between; align-items:center; margin-top:4px; }
.dr-pcard-agent { color:var(--dr-muted); font-size:14px; }
.dr-board { display:grid; grid-template-columns:repeat(3,minmax(0,1fr)); gap:16px; align-items:start; }
.dr-board-col h3 { font-size:17px; color:var(--dr-navy); margin:0 0 12px; }
.dr-board-col h3 span { color:#9AA0AE; font-weight:600; font-size:14.5px; }
.dr-board-empty { color:var(--dr-muted); border:1px dashed var(--dr-line); border-radius:12px; padding:18px; font-size:14.5px; background:#fff; }
.dr-deal { background:var(--dr-surface); border:1px solid var(--dr-line); border-left:4px solid var(--dr-clay); border-radius:12px; padding:16px; margin-bottom:12px; }
.dr-deal-navy { border-left-color:var(--dr-brand); }
.dr-deal-green { border-left-color:var(--dr-green); }
.dr-deal-muted { border-left-color:#B4B8C2; }
.dr-deal-who { display:flex; align-items:center; gap:10px; }
.dr-deal-who .dr-avatar { width:40px; height:40px; font-size:16px; }
.dr-deal-who b { font-size:17px; color:var(--dr-navy); }
.dr-deal-who span { display:block; color:var(--dr-muted); font-size:13.5px; }
.dr-deal-amt { font-size:22px; font-weight:800; color:var(--dr-navy); margin:12px 0 2px; font-variant-numeric:tabular-nums; }
.dr-deal-cond { color:var(--dr-muted); font-size:14px; }
.dr-deal-next { margin-top:12px; padding-top:11px; border-top:1px dashed var(--dr-line); font-size:14px; color:#4A5468; }
.dr-hero { display:flex; gap:18px; align-items:center; background:linear-gradient(120deg,#0C2B1E,#123B2A); color:#fff; border-radius:16px; padding:24px; margin-bottom:16px; }
.dr-hero-av .dr-avatar { width:78px; height:78px; font-size:30px; background:#F3EDE0; color:#123B2A; border:3px solid rgba(224,122,95,.65); }
.dr-hero-copy h2 { margin:0; padding:0; color:#fff; font-size:29px; }
.dr-hero-copy p { margin:5px 0 0; color:#C9D8CE; font-size:15.5px; }
.dr-hero-verdict { margin-left:auto; text-align:right; }
.dr-hero-verdict b { font-size:19px; color:#F3EDE0; }
.dr-hero-verdict span { display:block; color:#C9D8CE; font-size:13.5px; margin-top:3px; }
.dr-cbar-row { margin-bottom:15px; }
.dr-cbar-top { display:flex; justify-content:space-between; font-size:15px; margin-bottom:6px; color:var(--dr-navy); }
.dr-cbar-top span { color:var(--dr-muted); }
.dr-cbar { height:10px; background:#F1ECE0; border-radius:99px; position:relative; }
.dr-cbar i { display:block; height:100%; border-radius:99px; }
.dr-cbar-gold { background:var(--dr-clay); }
.dr-cbar-navy { background:var(--dr-brand); }
.dr-cbar em { position:absolute; top:-3px; width:2px; height:16px; background:#9AA0AE; }
.dr-point { display:flex; gap:10px; padding:11px 0; border-bottom:1px solid #F1ECE0; font-size:15.5px; color:var(--dr-ink); }
.dr-point:last-child { border-bottom:0; }
.dr-point span { color:var(--dr-muted); font-size:14px; }
.dr-point-dot { width:9px; height:9px; border-radius:50%; margin-top:8px; flex:none; background:var(--dr-green); }
.dr-point-warn { background:#A85B32; }
.dr-point-muted { background:#9AA0AE; }
@media (max-width:1100px) { .dr-pgrid { grid-template-columns:repeat(2,minmax(0,1fr)); } }
@media (max-width:700px) {
  .dr-pgrid, .dr-board { grid-template-columns:1fr; }
  .dr-hero { flex-wrap:wrap; } .dr-hero-verdict { margin-left:0; text-align:left; }
}

/* Stitch 토큰 병합 (v0.9.3): 카드 그림자·반경·호버 전환·숫자 글꼴 */
.dr-card { border-radius:var(--dr-radius-md); box-shadow:var(--dr-shadow-card); transition:border-color 150ms ease-out, box-shadow 150ms ease-out; }
.dr-card:hover { border-color:#D8CFBB; }
.dr-badge { border-radius:var(--dr-radius-full); }
.dr-table tbody tr { transition:background 150ms ease-out; }
.dr-table td { font-variant-numeric:tabular-nums; }
.dr-deal-amt, .dr-stat-num, .dr-hero-verdict b { font-family:var(--num); font-variant-numeric:tabular-nums; }
[data-testid="stSidebarNavLink"] { transition:background 150ms ease-out,color 150ms ease-out; border-radius:var(--dr-radius-sm); }
.stApp button { border-radius:var(--dr-radius-sm) !important; transition:background 150ms ease-out,color 150ms ease-out,border-color 150ms ease-out; }
.stApp input, .stApp textarea, .stApp [data-baseweb="select"] > div { border-radius:var(--dr-radius-sm) !important; }


/* 업무 관리 보드 (v0.9.4): 이번 주 달력 띠 + 세 열 업무 보드 */
.dr-week { display:grid; grid-template-columns:repeat(7,minmax(0,1fr)); gap:10px; margin:4px 0 20px; }
.dr-week-day { background:var(--dr-surface); border:1px solid var(--dr-line); border-radius:12px; padding:12px; text-align:center; box-shadow:var(--dr-shadow-card); }
.dr-week-day span { color:#9AA0AE; font-size:13px; font-weight:600; }
.dr-week-day b { display:block; font-size:21px; color:var(--dr-navy); font-family:var(--num); font-variant-numeric:tabular-nums; }
.dr-week-today { background:var(--dr-brand); border-color:var(--dr-brand); }
.dr-week-today span { color:#EBC9AE; }
.dr-week-today b { color:#fff; }
.dr-week-dot { width:7px; height:7px; border-radius:50%; background:var(--dr-clay); margin:7px auto 0; }
.dr-task { background:var(--dr-surface); border:1px solid var(--dr-line); border-left:4px solid var(--dr-clay); border-radius:12px; padding:16px; margin-bottom:12px; box-shadow:var(--dr-shadow-card); transition:border-color 150ms ease-out; }
.dr-task:hover { border-color:#D8CFBB; border-left-color:var(--dr-clay); }
.dr-task-red { border-left-color:var(--dr-red); }
.dr-task-red:hover { border-left-color:var(--dr-red); }
.dr-task-navy { border-left-color:var(--dr-brand); }
.dr-task-navy:hover { border-left-color:var(--dr-brand); }
.dr-task-green { border-left-color:var(--dr-green); opacity:.78; }
.dr-task-green:hover { border-left-color:var(--dr-green); }
.dr-task > b { font-size:17px; color:var(--dr-navy); }
.dr-task-meta { color:var(--dr-muted); font-size:14px; margin-top:4px; }
.dr-task-foot { display:flex; justify-content:space-between; align-items:center; margin-top:12px; gap:8px; }
.dr-task-who { display:flex; align-items:center; gap:7px; color:var(--dr-muted); font-size:14px; }
.dr-task-who .dr-avatar { width:28px; height:28px; font-size:13px; }
@media (max-width:700px) { .dr-week { grid-template-columns:repeat(4,minmax(0,1fr)); } }

/* 에이전트 상세 프로필 (시안 C): 히어로 + 2열 카드 + 금색 점선 타임라인 */
.dr-agent-hero { display:flex; gap:24px; align-items:center; flex-wrap:wrap; background:linear-gradient(120deg,#0C2B1E,#123B2A); color:#fff; border-radius:18px; padding:30px 34px; margin:6px 0 18px; border-bottom:4px dashed var(--dr-clay); }
.dr-agent-hero-av .dr-avatar { width:96px; height:96px; font-size:40px; background:#F3EDE0; color:#123B2A; border:4px solid rgba(243,237,224,.4); }
.dr-agent-hero-copy h2 { margin:0; padding:0; color:#fff; font-size:34px; line-height:1.2; }
.dr-agent-hero-copy p { margin:7px 0 0; color:#C9D8CE; font-size:16px; }
.dr-agent-hero-sub { font-size:14.5px !important; color:#A9BFAE !important; }
.dr-agent-stats { margin-left:auto; display:flex; gap:34px; text-align:center; flex-wrap:wrap; }
.dr-agent-stat b { display:block; font-size:38px; font-weight:900; color:#F3EDE0; font-family:var(--num); font-variant-numeric:tabular-nums; line-height:1.15; }
.dr-agent-stat span { color:#C9D8CE; font-weight:700; font-size:14px; }
.dr-profile-card { margin-bottom:18px; }
.dr-profile-card .dr-card-head h3 { font-size:21px; }
.dr-profile-row { display:flex; gap:14px; align-items:center; padding:13px 0; border-top:1px solid #F1ECE0; }
.dr-profile-row:first-of-type { border-top:0; padding-top:2px; }
.dr-profile-row .dr-avatar { width:52px; height:52px; font-size:20px; }
.dr-profile-main { min-width:0; }
.dr-profile-main b { font-size:18px; color:var(--dr-navy); }
.dr-profile-meta { color:var(--dr-muted); font-size:14.5px; margin-top:2px; }
.dr-profile-badge { margin-left:auto; flex:none; display:flex; gap:6px; }
.dr-profile-empty { color:var(--dr-muted); font-size:15px; line-height:1.6; padding:6px 0 4px; }
.dr-profile-card .dr-bar { height:12px; }
.dr-profile-card .dr-bar-top { font-size:15px; font-weight:700; color:var(--dr-navy); }
.dr-timeline { border-left:3px dashed var(--dr-clay); padding-left:18px; margin-left:4px; }
.dr-timeline-item { margin-bottom:16px; }
.dr-timeline-item:last-child { margin-bottom:2px; }
.dr-timeline-item b { font-size:16.5px; color:var(--dr-navy); }
.dr-timeline-desc { color:var(--dr-muted); font-size:14.5px; line-height:1.55; margin-top:3px; white-space:pre-line; }
@media (max-width:700px) {
  .dr-agent-hero { padding:24px; }
  .dr-agent-stats { margin-left:0; gap:22px; }
  .dr-agent-stat b { font-size:30px; }
}

/* 대시보드 제안 카드 (시안 A): 오늘 확인할 것 3칸 + 시스템 제안 카드 */
.dr-attn-grid { display:grid; grid-template-columns:repeat(3,minmax(0,1fr)); gap:16px; margin:4px 0 8px; }
.dr-attn { background:var(--dr-surface); border:1px solid var(--dr-line); border-top:5px solid var(--dr-clay);
  border-radius:14px; padding:20px; box-shadow:var(--dr-shadow-card); min-width:0; }
.dr-attn-red { border-top-color:#C0392B; }
.dr-attn-navy { border-top-color:var(--dr-brand); }
.dr-attn-pill { display:inline-block; padding:3px 12px; border-radius:999px; font-size:14px; font-weight:800; }
.dr-attn-pill-red { background:#FDECEA; color:#8E2418; }
.dr-attn-pill-navy { background:#E8EDF5; color:#22355E; }
.dr-attn-pill-gold { background:#F7E9DE; color:#7A3E1D; }
.dr-attn-num { font-size:40px; font-weight:900; color:var(--dr-navy); line-height:1.2; margin-top:8px;
  font-family:var(--num); font-variant-numeric:tabular-nums; }
.dr-attn-head { display:block; font-size:19px; color:var(--dr-navy); margin-top:4px;
  overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
.dr-attn-meta { color:var(--dr-muted); font-size:15px; margin-top:3px; }
.dr-sug { display:flex; gap:18px; align-items:center; background:var(--dr-surface);
  border:1px solid var(--dr-line); border-left:6px solid var(--dr-clay); border-radius:14px;
  padding:20px 22px; box-shadow:var(--dr-shadow-card); min-width:0; }
.dr-sug-av .dr-avatar { width:56px; height:56px; font-size:22px; }
.dr-sug-main { min-width:0; }
.dr-sug-reason { font-size:19px; font-weight:800; color:var(--dr-navy); line-height:1.45; }
.dr-sug-meta { color:var(--dr-muted); font-size:15px; margin-top:4px; line-height:1.55; }
.dr-sug-badge { margin-left:auto; flex:none; }
@media (max-width:900px) { .dr-attn-grid { grid-template-columns:1fr; } }
@media (max-width:700px) { .dr-sug { flex-wrap:wrap; } .dr-sug-badge { margin-left:0; } }


/* A·C 스타일 디자인 통일 + 야구 색감 (v0.9.6)
   A(제안 카드)·C(에이전트 상세)의 디자인 언어를 전 화면 공통으로 확장한다:
   다이아몬드 ◆ 섹션 마커, 금색 실밥 점선, 카드 상단/왼쪽 띠, 알약 배지.
   색 의미: 네이비=기본, 금색=강조·실밥, 잔디 그린=긍정·체결, 내야 흙=주의·만료. */

/* 페이지 헤더: 실밥 점선 구분 + 금색 다이아몬드 눈썹 마커 */
.dr-pagehead { border-bottom:var(--dr-stitch); }
.dr-eyebrow { color:#7A3E1D; }
.dr-eyebrow-dot { width:8px; height:8px; border-radius:2px; transform:rotate(45deg); background:var(--dr-gold); }
.dr-page-meta b { color:var(--dr-navy); }
.dr-meta-dot { background:var(--dr-grass); box-shadow:0 0 0 3px var(--dr-grass-soft); }

/* 섹션·카드 제목: 다이아몬드 마커로 통일 */
.dr-section h2 { font-size:20px; }
.dr-section h2::before { content:"◆ "; color:var(--dr-gold); font-size:15px; vertical-align:2px; }
.dr-card-head h3 { font-size:17.5px; }
.dr-card-head h3::before { content:"◆ "; color:var(--dr-gold); font-size:12.5px; vertical-align:2px; }
.dr-board-col h3::before { content:"◆ "; color:var(--dr-gold); font-size:12.5px; vertical-align:2px; }
/* Streamlit 기본 제목(st.subheader/markdown)도 같은 마커 */
.stApp [data-testid="stMarkdownContainer"] h2::before,
.stApp [data-testid="stMarkdownContainer"] h3::before,
.stApp [data-testid="stMarkdownContainer"] h4::before {
  content:"◆ "; color:var(--dr-gold); font-size:.62em; vertical-align:.18em;
}

/* KPI 카드: A안 3칸 카드처럼 상단 띠 (네이비·금색·잔디·흙 순환) */
.dr-kpi { border-top:5px solid var(--dr-brand); }
.dr-kpi-grid .dr-kpi:nth-child(2) { border-top-color:var(--dr-dirt); }
.dr-kpi-grid .dr-kpi:nth-child(3) { border-top-color:var(--dr-grass); }
.dr-kpi-grid .dr-kpi:nth-child(4) { border-top-color:var(--dr-dirt); }
.dr-kpi-label { color:var(--dr-muted); font-size:13.5px; }
.stApp [data-testid="stMetric"] { border-top:5px solid var(--dr-dirt); }

/* 선수 카드: 상단 클레이 띠 + 호버 시 잔디 그린 테두리 */
.dr-pcard { border-top:5px solid var(--dr-dirt); transition:border-color 150ms ease-out, box-shadow 150ms ease-out; }
.dr-pcard:hover { border-color:var(--dr-grass); border-top-color:var(--dr-dirt); box-shadow:0 4px 14px rgba(18,59,42,.12); }
.dr-stats { border-top:1px dashed rgba(192,57,43,.45); border-bottom:1px dashed rgba(192,57,43,.45); }

/* 상태 배지 색상 쌍: 체결=잔디, 주의·만료=흙, 진행=네이비 */
.dr-success { background:var(--dr-grass-soft); color:var(--dr-grass-deep); }
.dr-warning { background:var(--dr-dirt-soft); color:var(--dr-dirt-deep); }
.dr-info { background:var(--dr-brand-soft); color:var(--dr-navy); }
.dr-tone-success { color:var(--dr-grass); }
.dr-tone-warning { color:var(--dr-dirt); }

/* 막대·비교·점 목록 */
.dr-fill-success { background:var(--dr-grass); }
.dr-fill-warning { background:var(--dr-dirt); }
.dr-bar { background:#F1ECE0; }
.dr-point-dot { background:var(--dr-grass); }
.dr-point-warn { background:var(--dr-dirt); }
.dr-cbar-gold { background:var(--dr-grass); }
.dr-callout { border-color:#E5DCC8; background:var(--dr-dirt-soft); color:var(--dr-dirt-deep); }

/* 표: 네이비 머리글 + 실밥 레드 밑선, 행 호버는 연한 레드 톤 */
.dr-table th { background:var(--dr-brand-soft); color:var(--dr-navy); border-bottom:2px solid var(--dr-gold); font-size:12.5px; }
.dr-table td { color:var(--dr-ink); border-bottom:1px solid #F1ECE0; }
.dr-table tbody tr:hover { background:var(--dr-gold-soft); }
.dr-strong { color:var(--dr-navy); }
.dr-sub { color:#7A8CA8; }

/* 빈 안내: 실밥 점선 테두리 */
.dr-empty, .dr-board-empty { border:1px dashed rgba(192,57,43,.5); background:#FFFDF8; color:var(--dr-muted); }
.dr-profile-empty { border:1px dashed rgba(192,57,43,.5); background:#FFFDF8; border-radius:10px; padding:12px 14px; }

/* 활동 피드·타임라인 아이콘: 잔디 그린 톤 */
.dr-feed-ico { background:var(--dr-grass-soft); color:var(--dr-grass-deep); border-radius:50%; }
.dr-feed-item { border-bottom:1px solid #F1ECE0; }
.dr-tl { border-left:3px dashed rgba(192,57,43,.5); }
.dr-tl-dot { border-color:var(--dr-gold); }
.dr-tl-next { background:var(--dr-grass-soft); color:var(--dr-grass-deep); }
.dr-kv { border-bottom:1px solid #F1ECE0; }
.dr-k { color:var(--dr-muted); } .dr-v { color:var(--dr-navy); }

/* 협상·업무 보드: 체결/완료는 잔디, 주의는 흙 */
.dr-deal-green { border-left-color:var(--dr-grass); }
.dr-task-green { border-left-color:var(--dr-grass); }
.dr-task-green:hover { border-left-color:var(--dr-grass); }
.dr-week-today { background:linear-gradient(135deg,#1B2A4A,#14532D); border-color:var(--dr-brand); }
.dr-stage-success { background:var(--dr-grass-soft); border-color:#CBE3D2; }
.dr-stage-warning { background:var(--dr-dirt-soft); border-color:#E5DCC8; }
.dr-stage-info { background:var(--dr-brand-soft); border-color:#D8DEEA; }
.dr-attn { border-top-color:var(--dr-dirt); }
.dr-attn-red { border-top-color:#C0392B; }
.dr-attn-navy { border-top-color:var(--dr-brand); }
.dr-attn-pill-gold { background:var(--dr-dirt-soft); color:var(--dr-dirt-deep); }

/* 히어로(선수 분석·상세)도 C안처럼 실밥 점선 하단 */
.dr-hero { border-bottom:4px dashed var(--dr-gold); background:linear-gradient(120deg,#0C2B1E,#123B2A 70%,#1E7A46 135%); }

/* 탭: 네이비 연한 바탕, 선택 탭은 네이비 글자 + 금색 밑선 */
.stApp [data-testid="stTabs"] [data-baseweb="tab-list"] { background:var(--dr-brand-soft); border-color:#D8DEEA; }
.stApp [data-testid="stTabs"] button[role="tab"] { color:#5C6577; font-size:15px; }
.stApp [data-testid="stTabs"] button[role="tab"][aria-selected="true"] {
  color:var(--dr-navy); box-shadow:inset 0 -3px 0 var(--dr-gold), 0 1px 4px rgba(18,41,77,.10);
}

/* 버튼·입력: 네이비 기본, 호버·포커스는 금색 포인트 (옛 회녹색 제거) */
.stApp button[kind="primary"]:hover, .stApp [data-testid^="stBaseButton-primary"]:hover {
  box-shadow:0 4px 12px rgba(18,41,77,.22);
}
.stApp button[kind="secondary"], .stApp [data-testid^="stBaseButton-secondary"] {
  border-color:#D8DEEA; color:var(--dr-navy);
}
.stApp button[kind="secondary"]:hover, .stApp [data-testid^="stBaseButton-secondary"]:hover {
  border-color:var(--dr-gold); background:var(--dr-gold-soft); color:var(--dr-gold-deep);
}
.stApp [data-baseweb="input"] > div, .stApp [data-baseweb="textarea"],
.stApp [data-baseweb="select"] > div, .stApp [data-testid="stDateInput"] [data-baseweb="input"],
.stApp [data-testid="stNumberInputContainer"] { border-color:#D8DEEA; }
.stApp [data-baseweb="input"]:focus-within, .stApp [data-baseweb="textarea"]:focus-within,
.stApp [data-baseweb="select"] > div:focus-within {
  border-color:var(--dr-gold); box-shadow:0 0 0 3px rgba(168,91,50,.18);
}
.stApp [data-testid="stWidgetLabel"] p { color:var(--dr-navy); font-size:14px; }
.stApp [data-testid="stForm"] { border-top:5px solid var(--dr-gold); }
.stApp [data-testid="stExpander"] summary { color:var(--dr-navy); font-size:15px; }
.stApp [data-testid="stFileUploader"] section { border:1px dashed rgba(168,91,50,.55); background:#FFFDF8; }
.stApp hr { border-top:var(--dr-stitch); border-bottom:0; }
.stApp [data-testid="stCaptionContainer"] p { color:var(--dr-muted); font-size:13.5px; }
.stApp [data-testid="stProgress"] [data-baseweb="progress-bar"] > div { background:var(--dr-grass); }


/* 안내 박스(st.info 등): 금색 왼쪽 띠로 통일 */
.stApp [data-testid="stAlert"] { border-left:5px solid var(--dr-gold); background:#FFFDF8; }
.stApp [data-testid="stAlert"] p { font-size:15.5px; line-height:1.6; }

/* ===== v1.0.6 그래프 가독성: 리그 평균·추세·순위·범위 차트 ===== */
.dr-chart-note {
  color:#4C5870; font-size:14px; line-height:1.6; font-weight:500;
  margin-top:10px; padding:9px 13px; background:#FFFDF8;
  border:1px solid var(--dr-line); border-radius:10px;
}
/* 리그 평균 비교: 가운데=평균, 오른쪽=좋음, 왼쪽=아쉬움 */
.dr-lbar-scale {
  display:flex; justify-content:space-between; gap:10px; flex-wrap:wrap;
  font-size:13.5px; font-weight:800; color:#4C5870; margin-bottom:12px;
}
.dr-lbar-row { margin-bottom:18px; }
.dr-lbar-row:last-of-type { margin-bottom:4px; }
.dr-lbar-head {
  display:flex; justify-content:space-between; align-items:center; gap:12px;
  font-size:17px; color:var(--dr-navy);
}
.dr-lbar-verdict {
  font-size:13.5px; font-weight:800; padding:3px 12px; border-radius:999px;
  white-space:nowrap;
}
.dr-lbar-good { background:var(--dr-grass-soft); color:var(--dr-grass-deep); }
.dr-lbar-bad { background:var(--dr-dirt-soft); color:var(--dr-dirt-deep); }
.dr-lbar-similar { background:#EFE9D8; color:#5C6577; }
.dr-lbar-values { font-size:15.5px; color:#4C5870; margin:4px 0 8px; }
.dr-lbar-values b { color:var(--dr-navy); font-size:16.5px; }
.dr-lbar-track {
  position:relative; height:18px; border-radius:999px; overflow:hidden;
  border:1px solid var(--dr-line); background:#F7F2E4;
}
.dr-lbar-half { position:absolute; top:0; height:100%; width:50%; }
.dr-lbar-half-bad { left:0; background:rgba(168,91,50,.13); }
.dr-lbar-half-good { right:0; background:rgba(30,122,70,.13); }
.dr-lbar-fill { position:absolute; top:0; height:100%; }
.dr-lbar-fill-good { background:var(--dr-grass); border-radius:0 999px 999px 0; }
.dr-lbar-fill-bad { background:var(--dr-clay); border-radius:999px 0 0 999px; }
.dr-lbar-fill-similar { background:#9AA0AE; }
.dr-lbar-center {
  position:absolute; left:50%; top:0; width:3px; height:100%;
  margin-left:-1.5px; background:var(--dr-navy);
}
.dr-lbar-overflow {
  position:absolute; top:50%; transform:translateY(-50%);
  font-size:12px; font-weight:800; color:#FFFFFF;
  text-shadow:0 0 3px rgba(38,49,74,.55);
}
/* 시즌 추세 SVG */
.dr-trend-head {
  display:flex; justify-content:space-between; align-items:baseline; gap:12px;
  flex-wrap:wrap; margin:6px 0 4px; font-size:17px; color:var(--dr-navy);
}
.dr-trend-head span { font-size:14px; font-weight:700; color:#4C5870; }
.dr-trend-svg { display:block; width:100%; height:auto; }
/* 순위 막대 */
.dr-rank-row { margin-bottom:13px; }
.dr-rank-head {
  display:flex; justify-content:space-between; gap:12px;
  font-size:15.5px; color:var(--dr-ink); margin-bottom:6px;
}
.dr-rank-head b { color:var(--dr-navy); font-size:16.5px; white-space:nowrap; }
.dr-rank-track {
  height:16px; background:#F1ECE0; border:1px solid var(--dr-line);
  border-radius:999px; overflow:hidden;
}
.dr-rank-track i {
  display:block; height:100%;
  background:var(--dr-grass); border-radius:999px;
}
/* 예상 금액 범위 */
.dr-vrange { margin:14px 0 6px; }
.dr-vrange-track {
  position:relative; height:20px; background:#F7F2E4;
  border:1px solid var(--dr-line); border-radius:999px;
}
.dr-vrange-track i {
  position:absolute; top:0; height:100%; min-width:6px;
  background:rgba(30,122,70,.45); border-radius:999px;
}
.dr-vrange-track em {
  position:absolute; top:50%; transform:translate(-50%,-50%);
  font-style:normal; font-size:17px; color:var(--dr-navy);
}
.dr-vrange-labels {
  display:flex; justify-content:space-between; gap:12px; flex-wrap:wrap;
  margin-top:8px; font-size:15px; color:#4C5870;
}
.dr-vrange-labels b { color:var(--dr-navy); font-size:16px; }
/* 계약 현황·업무 처리 현황 막대: 더 굵고 큰 글씨로 */
.dr-bar-row { margin-bottom:17px; }
.dr-bar-top { font-size:15.5px; font-weight:700; color:var(--dr-navy); margin-bottom:8px; }
.dr-bar { height:15px; border:1px solid var(--dr-line); }

/* AI 보고서 (v1.0.8): 기존 카드·배지·실밥 디자인에 맞춘 보고서 전용 스타일 */
.dr-ai-principle {
  display:grid; grid-template-columns:repeat(3,minmax(0,1fr)); gap:18px;
  border-top:3px solid var(--dr-grass); margin-bottom:16px;
}
.dr-ai-step { display:flex; flex-direction:column; gap:5px; font-size:14.5px; color:#4C5870; line-height:1.55; }
.dr-ai-step b { color:var(--dr-navy); font-size:16.5px; }
.dr-ai-step-num {
  width:28px; height:28px; border-radius:50%; display:inline-flex;
  align-items:center; justify-content:center; background:var(--dr-grass-soft);
  color:var(--dr-grass-deep); font-weight:800; font-size:14px;
  border:2px dashed rgba(192,57,43,.45);
}
.dr-ai-scope { margin:14px 0 4px; display:flex; flex-direction:column; gap:9px; }
.dr-ai-scope-row { display:flex; flex-wrap:wrap; gap:7px; align-items:center; }
.dr-ai-scope-label { color:#666B78; font-size:13px; font-weight:800; min-width:86px; }
/* 보고서 본문 카드: st.container(key=...)가 만드는 st-key-* 클래스 사용 */
.stApp [class*="st-key-ai-report-body"] {
  background:#FFFFFF; border:1px solid var(--dr-line); border-radius:15px;
  padding:26px 30px; box-shadow:0 2px 7px rgba(34,54,39,.035);
  border-top:3px solid var(--dr-red);
}
.stApp [class*="st-key-ai-report-body"] [data-testid="stMarkdownContainer"] { font-size:16.5px; }
.stApp [class*="st-key-ai-report-body"] h1 { font-size:24px; }
.stApp [class*="st-key-ai-report-body"] h2 {
  font-size:20px; margin-top:26px; padding-bottom:7px;
  border-bottom:2px dashed rgba(192,57,43,.45);
}
.stApp [class*="st-key-ai-report-body"] h3 { font-size:17.5px; margin-top:20px; }
.stApp [class*="st-key-ai-report-body"] p,
.stApp [class*="st-key-ai-report-body"] li { line-height:1.75; }
@media (max-width: 900px) { .dr-ai-principle { grid-template-columns:1fr; } }

[data-testid="stSidebarContent"] [data-testid="stAlert"] { background:#FFF3C4 !important; }
[data-testid="stSidebarContent"] [data-testid="stAlert"] * { color:#4A3F00 !important; }

"""

