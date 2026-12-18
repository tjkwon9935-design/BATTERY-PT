"""구단 협상·제안 이력 관리와 체결 계약 연동 (v0.6.5)."""
from __future__ import annotations

import sqlite3
from datetime import date, datetime
from typing import Any

import pandas as pd

from .db import connect

NEGOTIATION_STATUSES = ("진행 중", "보류", "계약 성사", "결렬")
OPEN_STATUSES = ("진행 중", "보류")
CLOSED_STATUSES = ("계약 성사", "결렬")
PROPOSERS = ("구단", "에이전시")
CURRENCIES = ("KRW", "JPY", "USD")


def _iso_date(value: Any, label: str, *, required: bool = False) -> str | None:
    if value in (None, ""):
        if required:
            raise ValueError(f"{label}을(를) 입력하세요.")
        return None
    if isinstance(value, (date, datetime)):
        return value.strftime("%Y-%m-%d")
    try:
        return date.fromisoformat(str(value)).isoformat()
    except (TypeError, ValueError):
        raise ValueError(f"{label}은 YYYY-MM-DD 형식이어야 합니다.") from None


def _optional_amount(value: Any, label: str) -> float | None:
    if value in (None, "", 0, 0.0):
        return None
    try:
        amount = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"{label}은 숫자로 입력하세요.") from None
    if amount < 0:
        raise ValueError(f"{label}은 0 이상이어야 합니다.")
    return amount


def _event(conn: sqlite3.Connection, negotiation_id: int, event_type: str,
           description: str, event_date: str | None = None) -> None:
    conn.execute(
        "INSERT INTO negotiation_events (negotiation_id, event_date, event_type, description) "
        "VALUES (?, ?, ?, ?)",
        (negotiation_id, event_date or date.today().isoformat(), event_type, description),
    )


def create_negotiation(data: dict, db_path=None) -> int:
    """협상 건을 등록하고 가치평가가 연결되면 금액을 스냅샷으로 보관한다."""
    player_id = int(data.get("player_id") or 0)
    club_name = str(data.get("club_name") or "").strip()
    start_date = _iso_date(data.get("start_date"), "협상 시작일", required=True)
    currency = str(data.get("currency") or "").upper()
    status = data.get("status") or "진행 중"
    if not player_id:
        raise ValueError("협상 대상 선수를 선택하세요.")
    if not club_name:
        raise ValueError("협상 구단은 필수입니다.")
    if currency not in CURRENCIES:
        raise ValueError("통화를 선택하세요.")
    if status not in NEGOTIATION_STATUSES:
        raise ValueError("협상 상태를 확인하세요.")

    target_amount = _optional_amount(data.get("target_amount"), "에이전시 희망 금액")
    minimum_amount = _optional_amount(data.get("minimum_amount"), "내부 검토 최저선")
    if target_amount and minimum_amount and minimum_amount > target_amount:
        raise ValueError("내부 검토 최저선은 에이전시 희망 금액보다 클 수 없습니다.")

    with connect(db_path) as conn:
        player = conn.execute("SELECT player_id, league FROM players WHERE player_id = ?", (player_id,)).fetchone()
        if player is None:
            raise ValueError("등록된 선수를 찾을 수 없습니다.")
        league = str(data.get("league") or player["league"] or "기타")
        valuation_id = data.get("valuation_id")
        valuation_snapshot = {
            "valuation_low": None,
            "valuation_base": None,
            "valuation_high": None,
            "valuation_season_year": None,
            "valuation_role_group": None,
            "valuation_comparable_count": None,
            "valuation_confidence_label": None,
            "valuation_evidence_label": None,
        }
        if valuation_id not in (None, ""):
            valuation_row = conn.execute(
                "SELECT valuation_id, player_id, currency, estimate_low, estimate_base, estimate_high, "
                "season_year, role_group, comparable_count, confidence_label, evidence_label "
                "FROM player_valuations WHERE valuation_id = ?", (int(valuation_id),)
            ).fetchone()
            if valuation_row is None or int(valuation_row["player_id"]) != player_id:
                raise ValueError("선택한 가치평가가 해당 선수의 자료인지 확인하세요.")
            if valuation_row["currency"] != currency:
                raise ValueError("가치평가 자료와 협상 통화가 다릅니다.")
            valuation_snapshot = {
                "valuation_low": valuation_row["estimate_low"],
                "valuation_base": valuation_row["estimate_base"],
                "valuation_high": valuation_row["estimate_high"],
                "valuation_season_year": valuation_row["season_year"],
                "valuation_role_group": valuation_row["role_group"],
                "valuation_comparable_count": valuation_row["comparable_count"],
                "valuation_confidence_label": valuation_row["confidence_label"],
                "valuation_evidence_label": valuation_row["evidence_label"],
            }
        cur = conn.execute(
            """INSERT INTO negotiations
               (player_id, club_name, league, currency, status, start_date, target_season,
                assigned_agent, valuation_id, valuation_low, valuation_base, valuation_high,
                valuation_season_year, valuation_role_group, valuation_comparable_count,
                valuation_confidence_label, valuation_evidence_label,
                target_amount, minimum_amount, notes)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (player_id, club_name, league, currency, status, start_date,
             int(data["target_season"]) if data.get("target_season") else None,
             (str(data.get("assigned_agent") or "").strip() or None),
             int(valuation_id) if valuation_id not in (None, "") else None,
             valuation_snapshot["valuation_low"], valuation_snapshot["valuation_base"],
             valuation_snapshot["valuation_high"], valuation_snapshot["valuation_season_year"],
             valuation_snapshot["valuation_role_group"], valuation_snapshot["valuation_comparable_count"],
             valuation_snapshot["valuation_confidence_label"], valuation_snapshot["valuation_evidence_label"],
             target_amount, minimum_amount, (str(data.get("notes") or "").strip() or None)),
        )
        negotiation_id = int(cur.lastrowid)
        _event(conn, negotiation_id, "협상 등록", f"{club_name}과(와)의 협상을 등록했습니다.", start_date)
        return negotiation_id


def get_negotiation(negotiation_id: int, db_path=None) -> dict | None:
    with connect(db_path) as conn:
        row = conn.execute(
            """SELECT n.*, p.name AS player_name, p.portrait_key, p.position,
                      p.current_team, p.league AS player_league
               FROM negotiations n JOIN players p ON p.player_id = n.player_id
               WHERE n.negotiation_id = ?""", (int(negotiation_id),)
        ).fetchone()
    return dict(row) if row else None


def list_negotiations(player_id: int | None = None, status: str | None = None,
                      search: str = "", db_path=None,
                      assigned_agent: str | None = None) -> pd.DataFrame:
    sql = """SELECT n.*, p.name AS player_name, p.portrait_key
             FROM negotiations n JOIN players p ON p.player_id = n.player_id WHERE 1=1"""
    params: list[Any] = []
    if player_id is not None:
        sql += " AND n.player_id = ?"
        params.append(int(player_id))
    if status:
        sql += " AND n.status = ?"
        params.append(status)
    if assigned_agent:
        sql += " AND n.assigned_agent = ?"
        params.append(str(assigned_agent))
    if search.strip():
        pattern = f"%{search.strip()}%"
        sql += " AND (p.name LIKE ? OR n.club_name LIKE ? OR COALESCE(n.assigned_agent, '') LIKE ?)"
        params.extend([pattern, pattern, pattern])
    with connect(db_path) as conn:
        return pd.read_sql_query(
            sql + " ORDER BY n.start_date DESC, n.negotiation_id DESC", conn, params=params
        )


def list_offers(negotiation_id: int, db_path=None) -> pd.DataFrame:
    with connect(db_path) as conn:
        rows = conn.execute(
            """SELECT * FROM negotiation_offers WHERE negotiation_id = ?
               ORDER BY proposal_date, sequence_no""", (int(negotiation_id),)
        ).fetchall()
    return pd.DataFrame([dict(row) for row in rows])


def list_events(negotiation_id: int, db_path=None) -> pd.DataFrame:
    with connect(db_path) as conn:
        rows = conn.execute(
            """SELECT * FROM negotiation_events WHERE negotiation_id = ?
               ORDER BY event_date, event_id""", (int(negotiation_id),)
        ).fetchall()
    return pd.DataFrame([dict(row) for row in rows])


def list_player_valuations(player_id: int, db_path=None) -> pd.DataFrame:
    with connect(db_path) as conn:
        rows = conn.execute(
            """SELECT valuation_id, player_id, league, season_year, role_group,
                      estimate_low, estimate_base, estimate_high, currency,
                      confidence_label, evidence_label, created_at
               FROM player_valuations WHERE player_id = ?
               ORDER BY created_at DESC, valuation_id DESC""", (int(player_id),)
        ).fetchall()
    return pd.DataFrame([dict(row) for row in rows])


def add_offer(negotiation_id: int, data: dict, db_path=None) -> int:
    """구단 또는 에이전시의 제안을 새 이력으로 추가한다. 과거 제안은 덮어쓰지 않는다."""
    proposal_date = _iso_date(data.get("proposal_date"), "제안일", required=True)
    proposer = str(data.get("proposer") or "")
    if proposer not in PROPOSERS:
        raise ValueError("제안 주체는 구단 또는 에이전시여야 합니다.")
    try:
        annual_amount = float(data.get("annual_amount"))
    except (TypeError, ValueError):
        raise ValueError("연간 제안 금액을 입력하세요.") from None
    if annual_amount <= 0:
        raise ValueError("연간 제안 금액은 0보다 커야 합니다.")
    years = int(data.get("contract_years") or 1)
    if not 1 <= years <= 15:
        raise ValueError("계약 기간은 1~15년으로 입력하세요.")
    guaranteed = _optional_amount(data.get("guaranteed_amount"), "보장 금액")
    bonus = _optional_amount(data.get("signing_bonus"), "계약금")
    with connect(db_path) as conn:
        negotiation = conn.execute(
            "SELECT status FROM negotiations WHERE negotiation_id = ?", (int(negotiation_id),)
        ).fetchone()
        if negotiation is None:
            raise ValueError("협상 건을 찾을 수 없습니다.")
        if negotiation["status"] in CLOSED_STATUSES:
            raise ValueError("종료된 협상에는 새 제안을 추가할 수 없습니다. 상태를 먼저 변경하세요.")
        sequence = conn.execute(
            "SELECT COALESCE(MAX(sequence_no), 0) + 1 FROM negotiation_offers WHERE negotiation_id = ?",
            (int(negotiation_id),),
        ).fetchone()[0]
        cur = conn.execute(
            """INSERT INTO negotiation_offers
               (negotiation_id, sequence_no, proposal_date, proposer, annual_amount,
                contract_years, guaranteed_amount, signing_bonus, conditions, notes)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (int(negotiation_id), int(sequence), proposal_date, proposer, annual_amount,
             years, guaranteed, bonus, (str(data.get("conditions") or "").strip() or None),
             (str(data.get("notes") or "").strip() or None)),
        )
        return int(cur.lastrowid)


def delete_offer(offer_id: int, db_path=None) -> None:
    with connect(db_path) as conn:
        row = conn.execute(
            "SELECT o.negotiation_id, n.status FROM negotiation_offers o "
            "JOIN negotiations n ON n.negotiation_id = o.negotiation_id WHERE o.offer_id = ?",
            (int(offer_id),),
        ).fetchone()
        if row is None:
            return
        if row["status"] in CLOSED_STATUSES:
            raise ValueError("종료된 협상의 제안 이력은 수정할 수 없습니다. 협상을 다시 진행 상태로 바꾸세요.")
        conn.execute("DELETE FROM negotiation_offers WHERE offer_id = ?", (int(offer_id),))


def update_negotiation(negotiation_id: int, data: dict, db_path=None) -> None:
    allowed = {"status", "outcome_notes", "final_amount", "final_contract_years",
               "final_start_date", "final_end_date", "notes", "target_amount", "minimum_amount"}
    updates = {key: data[key] for key in allowed if key in data}
    if "status" in updates and updates["status"] not in NEGOTIATION_STATUSES:
        raise ValueError("협상 상태를 확인하세요.")
    if "final_amount" in updates:
        updates["final_amount"] = _optional_amount(updates["final_amount"], "최종 연간 계약 금액")
    for key, label in (("final_start_date", "최종 계약 시작일"), ("final_end_date", "최종 계약 종료일")):
        if key in updates:
            updates[key] = _iso_date(updates[key], label)
    if "final_contract_years" in updates and updates["final_contract_years"] not in (None, ""):
        years = int(updates["final_contract_years"])
        if not 1 <= years <= 15:
            raise ValueError("최종 계약 기간은 1~15년으로 입력하세요.")
        updates["final_contract_years"] = years
    if "target_amount" in updates:
        updates["target_amount"] = _optional_amount(updates["target_amount"], "에이전시 희망 금액")
    if "minimum_amount" in updates:
        updates["minimum_amount"] = _optional_amount(updates["minimum_amount"], "내부 검토 최저선")
    if updates.get("target_amount") and updates.get("minimum_amount") and updates["minimum_amount"] > updates["target_amount"]:
        raise ValueError("내부 검토 최저선은 에이전시 희망 금액보다 클 수 없습니다.")

    with connect(db_path) as conn:
        current = conn.execute(
            "SELECT * FROM negotiations WHERE negotiation_id = ?",
            (int(negotiation_id),),
        ).fetchone()
        if current is None:
            raise ValueError("협상 건을 찾을 수 없습니다.")
        if current["linked_contract_id"]:
            protected = ("status", "final_amount", "final_contract_years", "final_start_date", "final_end_date")
            changed = [key for key in protected if key in updates and updates[key] != current[key]]
            if changed:
                raise ValueError(
                    "이미 기존 계약 관리에 연결된 협상입니다. 최종 계약 내용은 계약 관리에서 수정하세요."
                )
        next_status = updates.get("status", current["status"])
        final_amount = updates.get("final_amount", current["final_amount"])
        if next_status == "계약 성사" and (final_amount is None or float(final_amount) <= 0):
            raise ValueError("계약 성사로 처리하려면 최종 연간 계약 금액을 입력하세요.")
        final_start = updates.get("final_start_date", current["final_start_date"])
        final_end = updates.get("final_end_date", current["final_end_date"])
        if final_start and final_end and final_end < final_start:
            raise ValueError("최종 계약 종료일은 시작일보다 빠를 수 없습니다.")
        next_target = updates.get("target_amount", current["target_amount"])
        next_minimum = updates.get("minimum_amount", current["minimum_amount"])
        if next_target and next_minimum and float(next_minimum) > float(next_target):
            raise ValueError("내부 검토 최저선은 에이전시 희망 금액보다 클 수 없습니다.")
        if updates:
            updates["updated_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            conn.execute(
                "UPDATE negotiations SET " + ", ".join(f"{key} = ?" for key in updates)
                + " WHERE negotiation_id = ?",
                [*updates.values(), int(negotiation_id)],
            )
        if next_status != current["status"]:
            _event(conn, int(negotiation_id), "상태 변경",
                   f"협상 상태를 '{current['status']}'에서 '{next_status}'(으)로 변경했습니다.")


def create_linked_contract(negotiation_id: int, db_path=None) -> int:
    """성사된 협상을 기존 계약 관리에 선수-구단 계약으로 등록한다."""
    with connect(db_path) as conn:
        row = conn.execute(
            """SELECT n.*, p.name AS player_name FROM negotiations n
               JOIN players p ON p.player_id = n.player_id WHERE n.negotiation_id = ?""",
            (int(negotiation_id),),
        ).fetchone()
        if row is None:
            raise ValueError("협상 건을 찾을 수 없습니다.")
        if row["status"] != "계약 성사":
            raise ValueError("계약이 성사된 협상만 기존 계약 관리에 등록할 수 있습니다.")
        if row["linked_contract_id"]:
            raise ValueError("이미 기존 계약 관리에 연결된 계약이 있습니다.")
        if not row["final_amount"] or row["final_amount"] <= 0:
            raise ValueError("최종 연간 계약 금액을 먼저 입력하세요.")
        if not row["final_start_date"] or not row["final_end_date"]:
            raise ValueError("기존 계약으로 등록하려면 최종 계약 시작일과 종료일을 입력하세요.")
        if row["final_end_date"] < row["final_start_date"]:
            raise ValueError("최종 계약 종료일은 시작일보다 빠를 수 없습니다.")
        note = (
            f"BATTERY 협상 #{int(negotiation_id)}에서 생성. "
            f"연간 계약 금액: {float(row['final_amount']):,.0f} {row['currency']}. "
            f"계약 기간: {row['final_contract_years'] or '미기재'}년."
        )
        if row["outcome_notes"]:
            note += f"\n협상 결과: {row['outcome_notes']}"
        cur = conn.execute(
            """INSERT INTO contracts
               (player_id, contract_type, counterparty, start_date, end_date,
                contract_status, contract_amount, currency, notes)
               VALUES (?, '선수-구단 계약', ?, ?, ?, '체결', ?, ?, ?)""",
            (row["player_id"], row["club_name"], row["final_start_date"], row["final_end_date"],
             row["final_amount"], row["currency"], note),
        )
        contract_id = int(cur.lastrowid)
        conn.execute(
            "UPDATE negotiations SET linked_contract_id = ?, updated_at = ? WHERE negotiation_id = ?",
            (contract_id, datetime.now().strftime("%Y-%m-%d %H:%M:%S"), int(negotiation_id)),
        )
        _event(conn, int(negotiation_id), "계약 등록", f"기존 계약 관리에 계약 #{contract_id}를 등록했습니다.")
        conn.execute(
            """INSERT INTO activities (player_id, activity_type, activity_date, description, assigned_agent)
               VALUES (?, '계약 협상', ?, ?, ?)""",
            (row["player_id"], date.today().isoformat(),
             f"{row['club_name']}과(와)의 협상 성사. 계약 관리 #{contract_id}에 연결했습니다.",
             row["assigned_agent"]),
        )
        return contract_id
