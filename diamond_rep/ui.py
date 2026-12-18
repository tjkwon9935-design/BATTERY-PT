"""여러 화면에서 공유하는 Streamlit UI 헬퍼."""
from __future__ import annotations

from datetime import date


import pandas as pd
import streamlit as st

from . import repository as repo
from .theme import has_value
from .portraits import PLAYER_PORTRAIT_KEYS, PLAYER_PORTRAIT_LABELS, portrait_path
from .constants import (
    BATS, CONTRACT_STATUSES, CONTRACT_TYPES, CURRENCIES, LEAGUES, POSITIONS, PLAYER_STATUSES, THROWS,
)


# --------------------------------------------------------------- 알림
def flash(message: str, kind: str = "success") -> None:
    """다음 rerun에서 보여줄 메시지를 저장한다 (저장 후 목록 갱신용)."""
    st.session_state["_flash"] = (kind, message)


def show_flash() -> None:
    item = st.session_state.pop("_flash", None)
    if item:
        kind, message = item
        getattr(st, kind)(message)



# ------------------------------------------------- 빈 화면·필터·오류 안내 (로드맵 v0.9.0)
def empty_notice(message: str) -> None:
    """데이터 자체가 없을 때의 안내. 다음 행동을 함께 적어 호출한다."""
    st.info(message)


def no_result_notice(subject: str) -> None:
    """검색·필터 조건에 맞는 결과가 없을 때의 통일 안내.

    subject는 '선수가', '협상 기록이'처럼 조사까지 포함해 넘긴다.
    """
    st.info(f"조건에 맞는 {subject} 없습니다. 검색어·필터를 바꾸거나 '필터 초기화'로 전체를 다시 보세요.")


def filter_reset_button(defaults: dict, key: str) -> None:
    """검색·필터 위젯을 기본값으로 되돌리는 버튼."""
    def _reset() -> None:
        for widget_key, value in defaults.items():
            st.session_state[widget_key] = value
    st.button("필터 초기화", key=key, on_click=_reset)


def form_error(exc: Exception) -> None:
    """폼 저장 실패 안내. 원인은 repository가 만든 쉬운 한국어 메시지를 그대로 보여준다."""
    st.error(f"저장하지 못했습니다. {exc}")


def required_hint() -> None:
    st.html('<span class="dr-required-hint">* 표시는 필수 입력입니다.</span>')

# --------------------------------------------------------------- 공통
def _select(label: str, options: list[str], value, key: str):
    """값이 목록에 없어도 유지되도록 하는 selectbox. 미선택 시 None."""
    opts = list(options)
    if has_value(value) and value not in opts:
        opts.append(value)
    index = opts.index(value) if has_value(value) else None
    return st.selectbox(label, opts, index=index, placeholder="선택", key=key)


def player_select(label: str, key: str, include_all: bool = False):
    """선수 선택 박스. 선택된 player_id(또는 전체 선택 시 None)를 반환한다.
    선수가 한 명도 없으면 안내 후 st.stop()."""
    df = repo.list_players()
    if df.empty:
        st.info("등록된 선수가 없습니다. 먼저 선수를 등록하세요.")
        st.stop()
    labels = {int(r.player_id): f"{r.name} · {r.current_team or '소속 미정'}" for r in df.itertuples()}
    options = ([None] if include_all else []) + list(labels)
    return st.selectbox(label, options, key=key,
                        format_func=lambda pid: "전체" if pid is None else labels[pid])


# ----------------------------------------------------------- 선수 폼
def player_fields(key: str, defaults: dict | None = None, statuses: list[str] = PLAYER_STATUSES) -> dict:
    """st.form 안에서 호출. 입력값을 repository 형식의 dict 로 반환한다."""
    d = defaults or {}
    required_hint()
    c1, c2 = st.columns(2)
    with c1:
        name = st.text_input("선수 이름 *", d.get("name") or "", key=f"{key}_name")
        birth = st.text_input("생년월일 / 출생 연도", d.get("birth_date") or "",
                              placeholder="1999-05-14 또는 1999", key=f"{key}_birth")
        nationality = st.text_input("국적", (d.get("nationality") or "") if defaults else "대한민국",
                                    key=f"{key}_nat")
        position = _select("포지션", POSITIONS, d.get("position"), f"{key}_pos")
        bats = _select("타격", BATS, d.get("bats"), f"{key}_bats")
        throws = _select("투구", THROWS, d.get("throws"), f"{key}_throws")
        height = st.text_input("키 (cm)", str(d.get("height_cm") or ""), placeholder="예: 185", key=f"{key}_height")
        weight = st.text_input("몸무게 (kg)", str(d.get("weight_kg") or ""), placeholder="예: 82", key=f"{key}_weight")
    with c2:
        team = st.text_input("현재 소속 구단", d.get("current_team") or "", key=f"{key}_team")
        league = _select("소속 리그", LEAGUES, d.get("league"), f"{key}_league")
        status_default = d.get("agency_status") or statuses[0]
        status = _select("관리 상태", statuses, status_default, f"{key}_status")
        saved_portrait = d.get("portrait_key") if defaults else None
        portrait_options = [None, *PLAYER_PORTRAIT_KEYS]
        portrait_index = portrait_options.index(saved_portrait) if saved_portrait in portrait_options else 0
        portrait_key = st.selectbox(
            "프로필 이미지", portrait_options, index=portrait_index,
            format_func=lambda value: "자동 배정" if value is None else PLAYER_PORTRAIT_LABELS[value],
            key=f"{key}_portrait",
        )
        st.caption("실존 인물이 아닌 AI 생성 가상 선수 이미지입니다.")
        saved_agent = d.get("assigned_agent") or ""
        registered_agents = repo.list_agents(status="활동")["name"].astype(str).tolist()
        agent_options = ["미지정", *registered_agents]
        if saved_agent and saved_agent not in agent_options:
            agent_options.append(saved_agent)
        agent_options.append("직접 입력")
        selected_agent = saved_agent if saved_agent in agent_options else "미지정"
        agent_choice = st.selectbox(
            "담당 에이전트", agent_options,
            index=agent_options.index(selected_agent), key=f"{key}_agent_choice",
        )
        if agent_choice == "직접 입력":
            agent = st.text_input("담당 에이전트 이름", saved_agent if saved_agent not in registered_agents else "",
                                  key=f"{key}_agent_custom")
        else:
            agent = "" if agent_choice == "미지정" else agent_choice
        career = st.text_area("주요 경력", d.get("career") or "", height=90, key=f"{key}_career")
        notes = st.text_area("참고 메모", d.get("notes") or "", height=90, key=f"{key}_notes")
    return dict(name=name, birth_date=birth, nationality=nationality, position=position, bats=bats,
                throws=throws, height_cm=height, weight_kg=weight, current_team=team, league=league, agency_status=status,
                assigned_agent=agent, career=career, notes=notes, portrait_key=portrait_key)


def show_player_portrait_gallery() -> None:
    """선수 등록/수정 폼에서 고를 수 있는 가상 이미지 미리보기."""
    with st.expander("가상 선수 프로필 이미지 미리보기", expanded=False):
        st.caption("모든 이미지는 BATTERY 데모용으로 생성한 가상 인물이며 실제 선수와 무관합니다.")
        cols = st.columns(4)
        for index, portrait_key in enumerate(PLAYER_PORTRAIT_KEYS):
            path = portrait_path(portrait_key)
            with cols[index % 4]:
                if path:
                    st.image(str(path), caption=PLAYER_PORTRAIT_LABELS[portrait_key], width=120)


# ----------------------------------------------------------- 계약 폼
def _to_date(value) -> date | None:
    return date.fromisoformat(value) if has_value(value) else None


def contract_fields(key: str, defaults: dict | None = None) -> dict:
    """st.form 안에서 호출. 선수(player_id)는 호출하는 쪽에서 채운다."""
    d = defaults or {}
    required_hint()
    c1, c2 = st.columns(2)
    with c1:
        ctype = _select("계약 유형 *", CONTRACT_TYPES, d.get("contract_type"), f"{key}_type")
        counterparty = st.text_input("계약 상대방 / 소속 구단", d.get("counterparty") or "", key=f"{key}_party")
        status = _select("계약 상태 *", CONTRACT_STATUSES, d.get("contract_status") or CONTRACT_STATUSES[0],
                         f"{key}_status")
        notes = st.text_area("계약 관련 메모", d.get("notes") or "", height=90, key=f"{key}_notes")
    with c2:
        start = st.date_input("계약 시작일", _to_date(d.get("start_date")) or date.today(),
                              format="YYYY-MM-DD", key=f"{key}_start")
        end = st.date_input("계약 종료일", _to_date(d.get("end_date")) or date.today(),
                            format="YYYY-MM-DD", key=f"{key}_end")
        amount = st.number_input("계약 금액 (선택 · 0이면 미입력)", min_value=0.0, step=1_000_000.0,
                                 value=float(d["contract_amount"]) if has_value(d.get("contract_amount")) else 0.0,
                                 format="%.0f", key=f"{key}_amount")
        currency = _select("통화", CURRENCIES, d.get("currency") or CURRENCIES[0], f"{key}_cur")
    return dict(contract_type=ctype, counterparty=counterparty, contract_status=status, notes=notes,
                start_date=start, end_date=end, contract_amount=amount or None,
                currency=currency if amount else None)
