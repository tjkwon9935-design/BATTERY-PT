"""읽기 쉬운 차트 표시 전용 모듈 (v1.0.6).

계산·판정은 기존 분석 모듈이 하고, 여기서는 이미 계산된 값을
어떻게 그릴지만 정한다. 새 수치를 만들지 않으며, 차이·비율은
넘겨받은 실제 값에서 그대로 계산해 표시한다.

- 리그 평균 비교: 가운데(리그 평균)에서 좋으면 오른쪽, 아쉬우면
  왼쪽으로 뻗는 막대. 막대 끝은 평균과 25% 차이이며, 그 이상은
  끝까지만 그리고 정확한 값은 숫자로 보여준다.
- 시즌 추세: 세로축을 데이터 범위에 맞춰 좁히되, 축 범위를
  화면에 명시해 변화가 과장돼 보이지 않게 한다.
- 순위 막대: 0부터 가장 큰 값까지의 비율.
- 가치 범위: 낮은 범위~높은 범위 구간과 기준 금액 위치.
"""
from __future__ import annotations

import html
import math
from typing import Callable, Iterable, Sequence

# 리그 평균 막대 한쪽 끝이 뜻하는 차이 비율 (25%).
LEAGUE_BAR_CAP = 0.25

_GRASS = "#1E7A46"
_GRASS_DEEP = "#14532D"
_NAVY = "#22355E"
_RED = "#C0392B"
_CLAY = "#A85B32"
_INK = "#26314A"
_MUTED = "#4C5870"
_LINE = "#E5DCC8"

_METRIC_DECIMALS = {
    "avg": 3, "obp": 3, "slg": 3, "ops": 3,
    "era": 2, "whip": 2, "k_per_9": 2, "bb_per_9": 2, "k_bb_ratio": 2,
    "hr_per_600_pa": 1, "bb_pct": 1, "k_pct": 1,
    "innings_pitched": 1,
}


def metric_decimals(metric_key: str) -> int:
    """지표별 표시 소수 자릿수. 모르는 지표는 소수 2자리."""
    return _METRIC_DECIMALS.get(str(metric_key), 2)


def _esc(value) -> str:
    return html.escape(str(value))


def fmt_value(value: float, decimals: int) -> str:
    return f"{float(value):,.{decimals}f}"


def fmt_signed(value: float, decimals: int) -> str:
    return f"{float(value):+,.{decimals}f}"


# ---------------------------------------------------------- 리그 평균 비교
def league_goodness(player_value: float, average_value: float,
                    higher_is_better: bool) -> float | None:
    """평균 대비 좋고 나쁨을 부호 있는 비율로. 양수면 평균보다 좋음.

    ERA·WHIP처럼 낮을수록 좋은 지표는 방향을 뒤집어, 화면에서는
    항상 오른쪽이 '좋음'이 되게 한다. 평균이 0이면 비율을 만들 수
    없어 None을 돌려준다.
    """
    if average_value == 0:
        return None
    ratio = (float(player_value) - float(average_value)) / abs(float(average_value))
    return ratio if higher_is_better else -ratio


def league_bar_fraction(goodness: float | None) -> float:
    """좋고 나쁨 비율 -> 막대 길이 비율(-1~1). 끝은 25% 차이."""
    if goodness is None or not math.isfinite(goodness):
        return 0.0
    return max(-1.0, min(1.0, goodness / LEAGUE_BAR_CAP))


def league_compare_bars(items: Iterable[dict]) -> str:
    """리그 평균 비교 막대 목록 HTML.

    items: label/player_value/average_value/higher_is_better/
           favorable(True·False·None)/decimals
    favorable 판정은 호출자(기존 분석 모듈)의 결과를 그대로 쓴다.
    """
    rows = []
    for item in items:
        player = float(item["player_value"])
        average = float(item["average_value"])
        higher = bool(item.get("higher_is_better", True))
        decimals = int(item.get("decimals", 3))
        goodness = league_goodness(player, average, higher)
        fraction = league_bar_fraction(goodness)
        width = abs(fraction) * 50.0
        left = 50.0 if fraction >= 0 else 50.0 - width

        favorable = item.get("favorable")
        if favorable is True:
            verdict, verdict_cls, fill_cls = "평균보다 좋음 ▲", "dr-lbar-good", "dr-lbar-fill-good"
        elif favorable is False:
            verdict, verdict_cls, fill_cls = "평균보다 아쉬움 ▼", "dr-lbar-bad", "dr-lbar-fill-bad"
        else:
            verdict, verdict_cls, fill_cls = "평균과 비슷 ●", "dr-lbar-similar", "dr-lbar-fill-similar"

        diff = player - average
        diff_text = fmt_signed(diff, decimals)
        if average != 0:
            diff_text += f" ({diff / abs(average) * 100:+.1f}%)"
        direction_note = "" if higher else " · 낮을수록 좋은 기록"

        overflow = ""
        if goodness is not None and abs(goodness) > LEAGUE_BAR_CAP:
            side = "right:2px" if goodness > 0 else "left:2px"
            arrow = "▶" if goodness > 0 else "◀"
            overflow = f'<span class="dr-lbar-overflow" style="{side}">{arrow}</span>'

        rows.append(
            '<div class="dr-lbar-row">'
            f'<div class="dr-lbar-head"><b>{_esc(item["label"])}</b>'
            f'<span class="dr-lbar-verdict {verdict_cls}">{verdict}</span></div>'
            f'<div class="dr-lbar-values">선수 <b>{fmt_value(player, decimals)}</b>'
            f' · 리그 평균 <b>{fmt_value(average, decimals)}</b>'
            f' · 차이 <b>{diff_text}</b>{direction_note}</div>'
            '<div class="dr-lbar-track">'
            '<span class="dr-lbar-half dr-lbar-half-bad"></span>'
            '<span class="dr-lbar-half dr-lbar-half-good"></span>'
            f'<i class="dr-lbar-fill {fill_cls}" style="left:{left:.1f}%;width:{width:.1f}%'
            f'{";min-width:4px" if width > 0 else ""}"></i>'
            '<em class="dr-lbar-center"></em>'
            f'{overflow}</div></div>'
        )
    if not rows:
        return ""
    scale = (
        '<div class="dr-lbar-scale"><span>◀ 평균보다 아쉬움</span>'
        '<span>가운데 선 = 리그 평균</span><span>평균보다 좋음 ▶</span></div>'
    )
    note = (
        '<div class="dr-chart-note">막대는 가운데(리그 평균)에서 시작해 '
        '좋으면 오른쪽, 아쉬우면 왼쪽으로 뻗습니다. 막대 끝은 평균과 25% 차이이며, '
        '그보다 큰 차이는 끝까지만 표시하고 정확한 값은 위 숫자로 확인하세요.</div>'
    )
    return scale + "".join(rows) + note


# ---------------------------------------------------------- 시즌 추세
def trend_axis(values: Sequence[float], decimals: int = 3) -> tuple[float, float]:
    """추세 차트 세로축 범위. 데이터 위아래로 여유를 두되 과장하지 않는다.

    변화 폭의 25%씩 위아래 여유를 두고, 표시 자릿수에 맞춰 바깥쪽으로
    반올림한다. 음수가 없는 기록은 축이 0 아래로 내려가지 않는다.
    """
    vals = [float(v) for v in values if v is not None and math.isfinite(float(v))]
    if not vals:
        raise ValueError("축 범위를 정할 값이 없습니다.")
    lo_v, hi_v = min(vals), max(vals)
    span = hi_v - lo_v
    if span == 0:
        pad = max(abs(hi_v) * 0.05, 5 * 10 ** (-decimals))
    else:
        pad = span * 0.25
    lo, hi = lo_v - pad, hi_v + pad
    if lo_v >= 0:
        lo = max(0.0, lo)
    factor = 10 ** decimals
    lo = math.floor(lo * factor) / factor
    hi = math.ceil(hi * factor) / factor
    if lo >= hi:
        hi = lo + 1 / factor
    return lo, hi


def trend_chart_parts(points: Sequence[tuple[str, float]], metric_label: str,
                      decimals: int = 3, higher_is_better: bool = True):
    """시즌별 추세 차트를 (제목 HTML, SVG 문자열, 안내 HTML)로 나눠 반환.

    중요: SVG를 st.html()에 그대로 넣으면 안 된다. Streamlit 프론트엔드는
    st.html() 내용을 DOMPurify의 HTML 프로필(USE_PROFILES html)로 정화하는데,
    이 프로필에는 SVG가 포함되지 않아 <svg> 요소가 통째로 제거된다.
    (v1.0.6에서 제목과 안내만 보이고 차트가 사라진 원인)
    그래서 SVG는 st.image()로 따로 렌더링해야 하며, 이 함수는 그럴 수 있게
    조각을 나눠 돌려준다. 데이터가 없으면 None.
    """
    pts = [(str(label), float(value)) for label, value in points
           if value is not None and math.isfinite(float(value))]
    if not pts:
        return None
    values = [v for _, v in pts]
    lo, hi = trend_axis(values, decimals)
    mid = (lo + hi) / 2

    width, height = 760, 360
    m_left, m_right, m_top, m_bottom = 88, 38, 44, 54
    plot_w = width - m_left - m_right
    plot_h = height - m_top - m_bottom

    def x_at(index: int) -> float:
        if len(pts) == 1:
            return m_left + plot_w / 2
        inset = 30
        return m_left + inset + index * (plot_w - 2 * inset) / (len(pts) - 1)

    def y_at(value: float) -> float:
        return m_top + (hi - value) / (hi - lo) * plot_h

    head = (
        f'<div class="dr-trend-head"><b>{_esc(metric_label)} 시즌별 변화</b>'
        f'<span>{"높을수록 좋은 기록" if higher_is_better else "낮을수록 좋은 기록"}</span></div>'
    )
    # st.image()로 단독 렌더링되므로 xmlns와 실제 크기가 필요하다.
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" '
        'font-family="Noto Sans KR, Apple SD Gothic Neo, Malgun Gothic, sans-serif" '
        f'role="img" aria-label="{_esc(metric_label)} 시즌별 변화 그래프">',
    ]
    # 가로 눈금선 3개 (축 아래·가운데·위)와 값 라벨
    for tick in (lo, mid, hi):
        y = y_at(tick)
        parts.append(
            f'<line x1="{m_left}" y1="{y:.1f}" x2="{width - m_right}" y2="{y:.1f}" '
            f'stroke="{_LINE}" stroke-width="1.5" stroke-dasharray="5 5"/>'
            f'<text x="{m_left - 12}" y="{y + 5:.1f}" text-anchor="end" '
            f'font-size="15" fill="{_MUTED}">{fmt_value(tick, decimals)}</text>'
        )
    coords = [(x_at(i), y_at(v)) for i, (_, v) in enumerate(pts)]
    if len(pts) >= 2:
        area = " ".join(f"{x:.1f},{y:.1f}" for x, y in coords)
        base_y = m_top + plot_h
        parts.append(
            f'<polygon points="{coords[0][0]:.1f},{base_y} {area} '
            f'{coords[-1][0]:.1f},{base_y}" fill="rgba(30,122,70,.10)"/>'
            f'<polyline points="{area}" fill="none" stroke="{_GRASS}" '
            'stroke-width="4" stroke-linejoin="round" stroke-linecap="round"/>'
        )
    # 시즌 라벨이 너무 많으면 일부만 보여주되, 값 라벨은 모든 점에 붙인다.
    season_step = max(1, math.ceil(len(pts) / 10))
    for i, ((label, value), (x, y)) in enumerate(zip(pts, coords)):
        is_last = i == len(pts) - 1
        fill = _RED if is_last and len(pts) >= 2 else _NAVY
        radius = 8 if is_last and len(pts) >= 2 else 6.5
        parts.append(
            f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{radius}" fill="{fill}" '
            'stroke="#FFFFFF" stroke-width="2.5"/>'
        )
        # 점이 많으면 값 라벨을 위/아래로 번갈아 겹침을 줄인다.
        below = len(pts) > 6 and i % 2 == 1
        value_y = y + 28 if below else y - 16
        parts.append(
            f'<text x="{x:.1f}" y="{value_y:.1f}" text-anchor="middle" '
            f'font-size="16" font-weight="700" fill="{_INK}">'
            f'{fmt_value(value, decimals)}</text>'
        )
        if i % season_step == 0 or is_last:
            parts.append(
                f'<text x="{x:.1f}" y="{height - 16}" text-anchor="middle" '
                f'font-size="15" font-weight="600" fill="{_MUTED}">{_esc(label)}</text>'
            )
    parts.append("</svg>")

    note_bits = [
        f"세로축 범위 {fmt_value(lo, decimals)} ~ {fmt_value(hi, decimals)}"
        " (0부터 시작하지 않고 변화가 보이도록 좁힌 축입니다)"
    ]
    if len(pts) >= 2:
        first_label, first_value = pts[0]
        last_label, last_value = pts[-1]
        note_bits.append(
            f"{first_label} {fmt_value(first_value, decimals)} → "
            f"{last_label} {fmt_value(last_value, decimals)}"
            f" (차이 {fmt_signed(last_value - first_value, decimals)})"
        )
    note = f'<div class="dr-chart-note">{" · ".join(_esc(b) for b in note_bits)}</div>'
    return head, "".join(parts), note


def trend_chart(points: Sequence[tuple[str, float]], metric_label: str,
                decimals: int = 3, higher_is_better: bool = True) -> str:
    """제목+SVG+안내를 합친 문자열. 테스트·점검용.

    화면 렌더링에는 쓰지 마라. st.html()이 SVG를 제거하므로
    theme.render_trend_chart()를 써야 한다.
    """
    result = trend_chart_parts(points, metric_label, decimals, higher_is_better)
    if result is None:
        return ""
    head, svg, note = result
    return head + svg + note


# ---------------------------------------------------------- 순위 막대
def rank_bars(items: Iterable[dict], note: str = "") -> str:
    """순위 가로 막대. items: label/value/value_text.

    막대 길이는 0부터 가장 큰 값까지의 비율이라, 값 차이를 그대로
    보여준다. 방향(낮을수록 좋은지)은 note로 함께 적어준다.
    """
    rows_data = list(items)
    if not rows_data:
        return ""
    max_value = max(float(r["value"]) for r in rows_data)
    rows = []
    for row in rows_data:
        value = float(row["value"])
        pct = (value / max_value * 100) if max_value > 0 and value > 0 else 0.0
        rows.append(
            '<div class="dr-rank-row">'
            f'<div class="dr-rank-head"><span>{_esc(row["label"])}</span>'
            f'<b>{_esc(row["value_text"])}</b></div>'
            f'<div class="dr-rank-track"><i style="width:{pct:.1f}%'
            f'{";min-width:4px" if pct > 0 else ""}"></i></div></div>'
        )
    note_html = f'<div class="dr-chart-note">{_esc(note)}</div>' if note else ""
    return "".join(rows) + note_html


# ---------------------------------------------------------- 가치 범위
def value_range_bar(low: float, base: float, high: float,
                    format_fn: Callable[[float], str]) -> str:
    """예상 금액 범위 막대: 낮은~높은 구간과 기준 금액(◆) 위치.

    축은 구간 양쪽에 여유를 두고, 축 범위를 글로 함께 표시한다.
    """
    low, base, high = float(low), float(base), float(high)
    span = high - low
    pad = span * 0.12 if span > 0 else max(abs(high) * 0.1, 1.0)
    axis_lo, axis_hi = low - pad, high + pad
    if low >= 0:
        axis_lo = max(0.0, axis_lo)

    def pct(value: float) -> float:
        return (value - axis_lo) / (axis_hi - axis_lo) * 100

    left, right, base_pct = pct(low), pct(high), pct(base)
    return (
        '<div class="dr-vrange">'
        '<div class="dr-vrange-track">'
        f'<i style="left:{left:.1f}%;width:{max(right - left, 0.0):.1f}%"></i>'
        f'<em style="left:{base_pct:.1f}%">◆</em></div>'
        '<div class="dr-vrange-labels">'
        f'<span>낮은 범위 <b>{_esc(format_fn(low))}</b></span>'
        f'<span>◆ 기준 금액 <b>{_esc(format_fn(base))}</b></span>'
        f'<span>높은 범위 <b>{_esc(format_fn(high))}</b></span></div>'
        f'<div class="dr-chart-note">막대는 낮은 범위부터 높은 범위까지의 구간이고, '
        f'◆는 기준 금액 위치입니다. 축 범위 {_esc(format_fn(axis_lo))} ~ '
        f'{_esc(format_fn(axis_hi))}.</div></div>'
    )
