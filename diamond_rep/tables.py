"""화면 공통 표 구성 (Stitch 디자인의 표 스타일)."""
from __future__ import annotations

from datetime import date, timedelta

import pandas as pd

from . import theme as t
from .constants import EXPIRING_DAYS


def _is_expiring(row: dict) -> bool:
    end = row.get("end_date")
    if row.get("contract_status") != "체결" or not t.has_value(end):
        return False
    today = date.today()
    return today.isoformat() <= end <= (today + timedelta(days=EXPIRING_DAYS)).isoformat()


def players_table(df: pd.DataFrame) -> None:
    def player_subtitle(r: dict) -> str | None:
        original = r.get("original_name")
        if original and original != r.get("name"):
            return f"원어명: {original} · 기본 데모 선수" if r.get("is_synthetic") else f"원어명: {original}"
        return "기본 데모 선수" if r.get("is_synthetic") else (t.fmt_date(r["birth_date"]) if t.has_value(r["birth_date"]) else None)

    t.table(t.records(df), [
        ("선수", lambda r: t.player_cell(r["name"], player_subtitle(r), r.get("portrait_key"))),
        ("포지션", lambda r: t.two_line(r["position"] or "-", " / ".join(x for x in (r["throws"], r["bats"]) if x) or None)),
        ("소속 / 리그", lambda r: t.two_line(r["current_team"] or "-", r["league"])),
        ("상태", lambda r: t.player_status_badge(r["agency_status"])),
        ("담당 에이전트", "assigned_agent"),
    ], empty="조건에 일치하는 선수가 없습니다.")


def contracts_table(df: pd.DataFrame, show_player: bool = True) -> None:
    def period(r: dict) -> str:
        return f'<span class="dr-num">{t.fmt_date(r["start_date"])} ~ {t.fmt_date(r["end_date"])}</span>'

    def status(r: dict) -> str:
        extra = " " + t.badge("만료 임박", "warning") if _is_expiring(r) else ""
        return t.contract_badge(r["contract_status"]) + extra

    cols = []
    if show_player:
        cols.append(("선수", lambda r: t.player_cell(r["player_name"], portrait_key=r.get("portrait_key"))))
    if show_player:
        cols.append(("담당 에이전트", lambda r: t.esc(r.get("assigned_agent")) or "미지정"))
    cols += [
        ("계약 유형", lambda r: t.two_line(r["contract_type"], r["counterparty"])),
        ("계약 기간", period),
        ("계약 금액", lambda r: f'<span class="dr-num">{t.esc(t.fmt_money(r["contract_amount"], r["currency"]))}</span>'),
        ("상태", status),
    ]
    t.table(t.records(df), cols, empty="등록된 계약이 없습니다.")
