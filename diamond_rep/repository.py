"""데이터 접근 계층 (CRUD + 집계). UI 코드는 SQL을 직접 다루지 않는다."""
from __future__ import annotations

import re
import sqlite3
from datetime import date, datetime, timedelta

import pandas as pd

from .constants import (
    ACTIVITY_TYPES, CONTRACT_ACTIVE, CONTRACT_STATUSES, CONTRACT_TYPES,
    EXPIRING_DAYS, PLAYER_STATUSES, PLAYER_STATUS_ACTIVE, PLAYER_STATUS_CLOSED,
    TASK_PRIORITIES, TASK_STATUSES, STAT_RECORD_TYPES,
)
from .db import connect
from .portraits import PLAYER_PORTRAIT_KEYS

PLAYER_FIELDS = ("name", "birth_date", "nationality", "position", "bats", "throws",
                 "height_cm", "weight_kg", "current_team", "league", "agency_status", "career",
                 "assigned_agent", "notes", "portrait_key", "is_synthetic", "synthetic_code")
CONTRACT_FIELDS = ("player_id", "contract_type", "counterparty", "start_date", "end_date",
                   "contract_status", "contract_amount", "currency", "notes")
ACTIVITY_FIELDS = ("player_id", "activity_type", "activity_date", "description",
                   "assigned_agent", "next_action", "next_action_date")
TASK_FIELDS = ("player_id", "title", "description", "due_date", "priority",
               "task_status", "assigned_agent")
SEASON_STAT_FIELDS = (
    "player_id", "season_year", "league", "team", "record_type", "games",
    "plate_appearances", "at_bats", "hits", "home_runs", "rbi", "walks",
    "strikeouts", "stolen_bases", "runs_scored", "doubles", "triples", "hit_by_pitch",
    "sacrifice_flies", "sacrifice_hits", "avg", "obp", "slg", "ops",
    "games_started", "innings_pitched", "wins", "losses", "saves", "holds",
    "pitch_strikeouts", "pitch_walks", "hits_allowed", "earned_runs", "home_runs_allowed",
    "era", "whip", "notes",
    "data_source",
)
_IP_RE = re.compile(r"^\d+(?:\.[0-2])?$")

_BIRTH_RE = re.compile(r"^\d{4}(-\d{2}-\d{2})?$")


# ---------------------------------------------------------------- helpers
def _clean(data: dict, allowed: tuple[str, ...]) -> dict:
    """허용된 컬럼만 남기고, 공백 문자열은 None, 날짜는 ISO 문자열로 변환."""
    out = {}
    for key in allowed:
        if key not in data:
            continue
        value = data[key]
        if isinstance(value, str):
            value = value.strip() or None
        elif isinstance(value, (date, datetime)):
            value = value.strftime("%Y-%m-%d")
        out[key] = value
    return out


def _insert(table: str, data: dict, db_path=None) -> int:
    cols = list(data)
    sql = f"INSERT INTO {table} ({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))})"
    with connect(db_path) as conn:
        return conn.execute(sql, [data[c] for c in cols]).lastrowid


def _update(table: str, pk: str, pk_value: int, data: dict, db_path=None) -> None:
    if not data:
        return
    sql = f"UPDATE {table} SET {', '.join(f'{c} = ?' for c in data)} WHERE {pk} = ?"
    with connect(db_path) as conn:
        conn.execute(sql, [*data.values(), pk_value])


def _delete(table: str, pk: str, pk_value: int, db_path=None) -> None:
    with connect(db_path) as conn:
        conn.execute(f"DELETE FROM {table} WHERE {pk} = ?", (pk_value,))


def _df(sql: str, params=(), db_path=None) -> pd.DataFrame:
    with connect(db_path) as conn:
        return pd.read_sql_query(sql, conn, params=params)


# ---------------------------------------------------------------- players
def _validate_player(data: dict) -> None:
    if "name" in data and not data["name"]:
        raise ValueError("선수 이름은 필수입니다.")
    birth = data.get("birth_date")
    if birth:
        if not _BIRTH_RE.match(birth):
            raise ValueError("생년월일은 YYYY-MM-DD 또는 YYYY 형식으로 입력하세요.")
        if len(birth) == 10:
            try:
                datetime.strptime(birth, "%Y-%m-%d")
            except ValueError:
                raise ValueError("존재하지 않는 날짜입니다.") from None
    status = data.get("agency_status")
    if status is not None and status not in PLAYER_STATUSES:
        raise ValueError(f"알 수 없는 관리 상태입니다: {status}")
    portrait_key = data.get("portrait_key")
    if portrait_key is not None and portrait_key not in PLAYER_PORTRAIT_KEYS:
        raise ValueError("선택할 수 없는 프로필 이미지입니다.")
    for field, label, low, high in (("height_cm", "키", 100, 250), ("weight_kg", "몸무게", 30, 200)):
        value = data.get(field)
        if value is not None:
            try:
                number = float(value)
            except (TypeError, ValueError):
                raise ValueError(f"{label}는 숫자로 입력하세요.") from None
            if not low <= number <= high:
                raise ValueError(f"{label}는 {low}~{high} 범위로 입력하세요.")
            data[field] = number


def add_player(data: dict, db_path=None) -> int:
    clean = _clean(data, PLAYER_FIELDS)
    clean.setdefault("agency_status", PLAYER_STATUS_ACTIVE)
    if not clean.get("name"):
        raise ValueError("선수 이름은 필수입니다.")
    _validate_player(clean)
    player_id = _insert("players", clean, db_path)
    if clean.get("assigned_agent"):
        with connect(db_path) as conn:
            conn.execute("INSERT OR IGNORE INTO agents (name) VALUES (?)", (clean["assigned_agent"],))
    if not clean.get("portrait_key"):
        portrait_key = PLAYER_PORTRAIT_KEYS[(player_id - 1) % len(PLAYER_PORTRAIT_KEYS)]
        _update("players", "player_id", player_id, {"portrait_key": portrait_key}, db_path)
    return player_id


def update_player(player_id: int, data: dict, db_path=None) -> None:
    clean = _clean(data, PLAYER_FIELDS)
    _validate_player(clean)
    _update("players", "player_id", player_id, clean, db_path)
    if clean.get("assigned_agent"):
        with connect(db_path) as conn:
            conn.execute("INSERT OR IGNORE INTO agents (name) VALUES (?)", (clean["assigned_agent"],))


def delete_player(player_id: int, db_path=None) -> None:
    """선수 삭제 시 연결된 계약/활동 이력도 함께 삭제된다 (ON DELETE CASCADE)."""
    _delete("players", "player_id", player_id, db_path)


def get_player(player_id: int, db_path=None) -> dict | None:
    with connect(db_path) as conn:
        row = conn.execute("SELECT * FROM players WHERE player_id = ?", (player_id,)).fetchone()
    return dict(row) if row else None


def list_players(search: str = "", statuses: list[str] | None = None,
                 position: str | None = None, db_path=None, *, include_analysis_dataset: bool = False,
                 assigned_agent: str | None = None) -> pd.DataFrame:
    """CRM에서 관리하는 선수를 반환한다. 이전 버전 호환을 위해 include_analysis_dataset 인자를 유지한다."""
    sql = ("SELECT p.*, (SELECT MAX(a.activity_date) FROM activities a WHERE a.player_id = p.player_id) "
           "AS last_activity FROM players p WHERE 1=1")
    params: list = []
    if search and search.strip():
        like = f"%{search.strip()}%"
        sql += " AND (name LIKE ? OR COALESCE(original_name, '') LIKE ? OR current_team LIKE ? OR assigned_agent LIKE ?)"
        params += [like, like, like, like]
    if statuses:
        sql += f" AND agency_status IN ({', '.join('?' * len(statuses))})"
        params += list(statuses)
    if position:
        sql += " AND position = ?"
        params.append(position)
    if assigned_agent:
        sql += " AND assigned_agent = ?"
        params.append(str(assigned_agent))
    return _df(sql + " ORDER BY name", params, db_path)


# ------------------------------------------------------- baseball information
_STAT_INTEGER_FIELDS = (
    "games", "plate_appearances", "at_bats", "hits", "home_runs", "rbi", "walks",
    "strikeouts", "stolen_bases", "runs_scored", "doubles", "triples", "hit_by_pitch",
    "sacrifice_flies", "sacrifice_hits", "games_started", "wins", "losses", "saves", "holds",
    "pitch_strikeouts", "pitch_walks", "hits_allowed", "earned_runs", "home_runs_allowed",
)
_STAT_RATE_FIELDS = ("avg", "obp", "slg", "ops", "era", "whip")
_BATTING_FIELDS = ("plate_appearances", "at_bats", "hits", "home_runs", "rbi", "walks",
                   "strikeouts", "stolen_bases", "runs_scored", "doubles", "triples", "hit_by_pitch",
                   "sacrifice_flies", "sacrifice_hits", "avg", "obp", "slg", "ops")
_PITCHING_FIELDS = ("games_started", "innings_pitched", "wins", "losses", "saves", "holds",
                    "pitch_strikeouts", "pitch_walks", "hits_allowed", "earned_runs",
                    "home_runs_allowed", "era", "whip")


def _validate_season_stat(data: dict) -> None:
    if data.get("record_type") not in STAT_RECORD_TYPES:
        raise ValueError("기록 유형은 타자 또는 투수로 선택하세요.")
    try:
        season = int(data.get("season_year"))
    except (TypeError, ValueError):
        raise ValueError("시즌 연도를 올바르게 입력하세요.") from None
    if not 1900 <= season <= date.today().year + 1:
        raise ValueError("시즌 연도는 1900년부터 내년까지 입력할 수 있습니다.")
    data["season_year"] = season
    if not data.get("league"):
        raise ValueError("소속 리그를 선택하세요.")
    if not data.get("team"):
        data["team"] = ""

    for field in _STAT_INTEGER_FIELDS:
        value = data.get(field)
        if value is None:
            continue
        try:
            number = int(value)
        except (TypeError, ValueError):
            raise ValueError(f"{field} 값은 정수로 입력하세요.") from None
        if number < 0:
            raise ValueError("야구 기록은 음수로 입력할 수 없습니다.")
        data[field] = number

    for field in _STAT_RATE_FIELDS:
        value = data.get(field)
        if value is None:
            continue
        try:
            number = float(value)
        except (TypeError, ValueError):
            raise ValueError(f"{field} 값은 숫자로 입력하세요.") from None
        # SLG는 한 타석에서 2루타·3루타·홈런을 누적하므로 1.000을 초과할 수 있다.
        # OPS는 OBP + SLG이므로 AVG/OBP와 다른 상한을 적용한다.
        upper = {"ops": 5.0, "slg": 4.0, "era": 30.0, "whip": 10.0}.get(field, 1.0)
        if not 0 <= number <= upper:
            raise ValueError(f"{field} 값이 허용 범위를 벗어났습니다.")
        data[field] = number

    ip = data.get("innings_pitched")
    if ip is not None and not _IP_RE.fullmatch(str(ip)):
        raise ValueError("투구 이닝은 125, 125.1, 125.2 형식으로 입력하세요.")

    if data["record_type"] == "투수":
        games, starts = data.get("games"), data.get("games_started")
        if games is not None and starts is not None and starts > games:
            raise ValueError("선발 등판 수는 전체 경기 수보다 많을 수 없습니다.")

    if data["record_type"] == "타자":
        for field in _PITCHING_FIELDS:
            data[field] = None
        ab, hits, hr = data.get("at_bats"), data.get("hits"), data.get("home_runs")
        pa = data.get("plate_appearances")
        if ab is not None and hits is not None and hits > ab:
            raise ValueError("안타 수는 타수보다 많을 수 없습니다.")
        if hits is not None and hr is not None and hr > hits:
            raise ValueError("홈런 수는 안타 수보다 많을 수 없습니다.")
        if pa is not None and ab is not None and pa < ab:
            raise ValueError("타석 수는 타수보다 적을 수 없습니다.")
        doubles, triples = data.get("doubles"), data.get("triples")
        if hits is not None and all(v is not None for v in (doubles, triples, hr)):
            if doubles + triples + hr > hits:
                raise ValueError("2루타·3루타·홈런 합계는 안타 수를 초과할 수 없습니다.")
        if hr is not None and data.get("rbi") is not None and data["rbi"] < hr:
            raise ValueError("타점은 홈런 수보다 적을 수 없습니다.")
        # 세부 원시 기록이 모두 입력된 경우에만 비율 기록의 수학적 일관성을 검증한다.
        if all(data.get(k) is not None for k in ("plate_appearances", "at_bats", "walks", "hit_by_pitch", "sacrifice_flies", "sacrifice_hits")):
            expected_pa = (data["at_bats"] + data["walks"] + data["hit_by_pitch"]
                           + data["sacrifice_flies"] + data["sacrifice_hits"])
            if data["plate_appearances"] != expected_pa:
                raise ValueError("타석(PA)은 AB + BB + HBP + SF + SH 합계와 일치해야 합니다.")
        if all(data.get(k) is not None for k in ("hits", "at_bats")) and data.get("avg") is not None and data["at_bats"] > 0:
            if abs(data["avg"] - round(data["hits"] / data["at_bats"], 3)) > 0.0011:
                raise ValueError("타율(AVG)이 안타와 타수로 계산한 값과 일치하지 않습니다.")
        if all(data.get(k) is not None for k in ("hits", "walks", "hit_by_pitch", "at_bats", "sacrifice_flies")) and data.get("obp") is not None:
            denom = data["at_bats"] + data["walks"] + data["hit_by_pitch"] + data["sacrifice_flies"]
            if denom > 0 and abs(data["obp"] - round((data["hits"] + data["walks"] + data["hit_by_pitch"]) / denom, 3)) > 0.0011:
                raise ValueError("출루율(OBP)이 원시 기록으로 계산한 값과 일치하지 않습니다.")
        if all(data.get(k) is not None for k in ("hits", "at_bats", "home_runs", "doubles", "triples")) and data.get("slg") is not None:
            if data["at_bats"] > 0:
                total_bases = data["hits"] + data["doubles"] + 2 * data["triples"] + 3 * data["home_runs"]
                if abs(data["slg"] - round(total_bases / data["at_bats"], 3)) > 0.0011:
                    raise ValueError("장타율(SLG)이 안타 유형별 기록으로 계산한 값과 일치하지 않습니다.")
        if data.get("ops") is not None and data.get("obp") is not None and data.get("slg") is not None:
            if abs(data["ops"] - round(data["obp"] + data["slg"], 3)) > 0.0011:
                raise ValueError("OPS는 OBP와 SLG의 합계와 일치해야 합니다.")
    # 투수 기록의 불필요한 타격 필드는 저장하지 않아 화면/데이터 해석을 명확히 한다.
    else:
        for field in _BATTING_FIELDS:
            data[field] = None
        games, starts = data.get("games"), data.get("games_started")
        if games is not None and starts is not None and starts > games:
            raise ValueError("선발 등판 수는 전체 경기 수보다 많을 수 없습니다.")
        if games is not None:
            if data.get("wins") is not None and data.get("losses") is not None and data["wins"] + data["losses"] > games:
                raise ValueError("승리와 패배의 합계는 등판 경기 수를 초과할 수 없습니다.")
            if data.get("saves") is not None and data.get("holds") is not None and data["saves"] + data["holds"] > games:
                raise ValueError("세이브와 홀드의 합계는 등판 경기 수를 초과할 수 없습니다.")
        if data.get("home_runs_allowed") is not None and data.get("hits_allowed") is not None:
            if data["home_runs_allowed"] > data["hits_allowed"]:
                raise ValueError("피홈런은 피안타보다 많을 수 없습니다.")
        if ip is not None and str(ip).strip() and all(data.get(k) is not None for k in ("earned_runs",)) and data.get("era") is not None:
            m = _IP_RE.fullmatch(str(ip))
            parts = str(ip).split(".")
            outs = int(parts[0]) * 3 + (int(parts[1]) if len(parts) > 1 else 0)
            if outs > 0:
                innings = outs / 3
                if abs(data["era"] - round(data["earned_runs"] * 9 / innings, 2)) > 0.011:
                    raise ValueError("ERA가 자책점과 투구 이닝으로 계산한 값과 일치하지 않습니다.")
        if ip is not None and str(ip).strip() and all(data.get(k) is not None for k in ("hits_allowed", "pitch_walks")) and data.get("whip") is not None:
            m = _IP_RE.fullmatch(str(ip))
            parts = str(ip).split(".")
            outs = int(parts[0]) * 3 + (int(parts[1]) if len(parts) > 1 else 0)
            if outs > 0:
                innings = outs / 3
                if abs(data["whip"] - round((data["hits_allowed"] + data["pitch_walks"]) / innings, 2)) > 0.011:
                    raise ValueError("WHIP이 피안타·볼넷·투구 이닝으로 계산한 값과 일치하지 않습니다.")


def add_season_stat(data: dict, db_path=None) -> int:
    clean = _clean(data, SEASON_STAT_FIELDS)
    clean.setdefault("data_source", "manual")
    if not clean.get("player_id"):
        raise ValueError("기록을 등록할 선수를 선택하세요.")
    _validate_season_stat(clean)
    try:
        return _insert("player_season_stats", clean, db_path)
    except sqlite3.IntegrityError as exc:
        if "UNIQUE" in str(exc).upper():
            raise ValueError("같은 선수·시즌·리그·구단·기록 유형이 이미 등록되어 있습니다.") from None
        raise


def update_season_stat(stat_id: int, data: dict, db_path=None) -> None:
    current = get_season_stat(stat_id, db_path)
    if current is None:
        raise ValueError("존재하지 않는 시즌 기록입니다.")
    clean_input = _clean(data, SEASON_STAT_FIELDS)
    # 일반 수정은 수동 입력 기록으로 전환한다. 기존 가상 데이터의 출처는 명시적으로 전달해 보존한다.
    if "data_source" not in clean_input:
        clean_input["data_source"] = "manual"
    merged = {**current, **clean_input}
    _validate_season_stat(merged)
    clean = _clean(merged, SEASON_STAT_FIELDS)
    clean.pop("player_id", None)
    try:
        _update("player_season_stats", "stat_id", stat_id, clean, db_path)
    except sqlite3.IntegrityError as exc:
        if "UNIQUE" in str(exc).upper():
            raise ValueError("같은 선수·시즌·리그·구단·기록 유형이 이미 등록되어 있습니다.") from None
        raise


def delete_season_stat(stat_id: int, db_path=None) -> None:
    _delete("player_season_stats", "stat_id", stat_id, db_path)


def get_season_stat(stat_id: int, db_path=None) -> dict | None:
    with connect(db_path) as conn:
        row = conn.execute("SELECT * FROM player_season_stats WHERE stat_id = ?", (stat_id,)).fetchone()
    return dict(row) if row else None


def list_season_stats(player_id: int | None = None, record_type: str | None = None,
                      season_year: int | None = None, db_path=None) -> pd.DataFrame:
    sql = ("SELECT s.*, p.name AS player_name, p.is_synthetic AS is_synthetic, "
           "p.synthetic_code AS synthetic_code FROM player_season_stats s "
           "JOIN players p ON p.player_id = s.player_id WHERE 1=1")
    params: list = []
    if player_id is not None:
        sql += " AND s.player_id = ?"
        params.append(player_id)
    if record_type:
        sql += " AND s.record_type = ?"
        params.append(record_type)
    if season_year is not None:
        sql += " AND s.season_year = ?"
        params.append(int(season_year))
    return _df(sql + " ORDER BY s.season_year DESC, s.record_type, s.league, s.team", params, db_path)



# -------------------------------------------------------------- contracts
def _validate_contract(data: dict) -> None:
    if data.get("contract_type") not in CONTRACT_TYPES:
        raise ValueError("계약 유형을 선택하세요.")
    if data.get("contract_status") not in CONTRACT_STATUSES:
        raise ValueError("계약 상태를 선택하세요.")
    start, end = data.get("start_date"), data.get("end_date")
    for label, value in (("시작일", start), ("종료일", end)):
        if value:
            try:
                date.fromisoformat(value)
            except (TypeError, ValueError):
                raise ValueError(f"계약 {label}은 YYYY-MM-DD 형식이어야 합니다.") from None
    if start and end and end < start:
        raise ValueError("계약 종료일은 시작일보다 빠를 수 없습니다.")
    amount = data.get("contract_amount")
    if amount is not None and amount < 0:
        raise ValueError("계약 금액은 0 이상이어야 합니다.")


def add_contract(data: dict, db_path=None) -> int:
    clean = _clean(data, CONTRACT_FIELDS)
    clean.setdefault("contract_status", CONTRACT_STATUSES[0])
    if not clean.get("player_id"):
        raise ValueError("계약 대상 선수를 선택하세요.")
    _validate_contract(clean)
    return _insert("contracts", clean, db_path)


def update_contract(contract_id: int, data: dict, db_path=None) -> None:
    clean = _clean(data, CONTRACT_FIELDS)
    _validate_contract(clean)
    _update("contracts", "contract_id", contract_id, clean, db_path)


def delete_contract(contract_id: int, db_path=None) -> None:
    _delete("contracts", "contract_id", contract_id, db_path)


def get_contract(contract_id: int, db_path=None) -> dict | None:
    with connect(db_path) as conn:
        row = conn.execute("SELECT * FROM contracts WHERE contract_id = ?", (contract_id,)).fetchone()
    return dict(row) if row else None


def list_contracts(player_id: int | None = None, status: str | None = None,
                   contract_type: str | None = None, db_path=None,
                   assigned_agent: str | None = None) -> pd.DataFrame:
    sql = ("SELECT c.contract_id, c.player_id, p.name AS player_name, p.portrait_key, p.assigned_agent, c.contract_type, c.counterparty, "
           "c.start_date, c.end_date, c.contract_status, c.contract_amount, c.currency, c.notes "
           "FROM contracts c JOIN players p ON p.player_id = c.player_id WHERE 1=1")
    params: list = []
    if player_id:
        sql += " AND c.player_id = ?"
        params.append(player_id)
    if status:
        sql += " AND c.contract_status = ?"
        params.append(status)
    if contract_type:
        sql += " AND c.contract_type = ?"
        params.append(contract_type)
    if assigned_agent:
        sql += " AND p.assigned_agent = ?"
        params.append(str(assigned_agent))
    return _df(sql + " ORDER BY c.end_date IS NULL, c.end_date", params, db_path)


def expiring_contracts(days: int = EXPIRING_DAYS, today: date | None = None, db_path=None) -> pd.DataFrame:
    """'체결' 상태이며 종료일이 오늘~today+days 이내인 계약."""
    today = today or date.today()
    limit = today + timedelta(days=days)
    df = _df(
        "SELECT c.contract_id, p.name AS player_name, c.contract_type, c.counterparty, c.end_date "
        "FROM contracts c JOIN players p ON p.player_id = c.player_id "
        "WHERE c.contract_status = ? AND c.end_date BETWEEN ? AND ? ORDER BY c.end_date",
        (CONTRACT_ACTIVE, today.isoformat(), limit.isoformat()), db_path)
    if not df.empty:
        df["days_left"] = (pd.to_datetime(df["end_date"]) - pd.Timestamp(today)).dt.days
    else:
        df["days_left"] = pd.Series(dtype="int64")
    return df


def contract_deadlines(days: int = EXPIRING_DAYS, today: date | None = None, db_path=None) -> pd.DataFrame:
    """종료일이 지났거나 지정 기간 내 도래하는 체결 계약을 반환한다.

    종료일이 지났더라도 계약 상태를 자동 변경하지 않는다. 실제 갱신/종료 여부를
    담당자가 확인할 수 있도록 '기간 경과'로 표시한다.
    """
    today = today or date.today()
    limit = today + timedelta(days=days)
    df = _df(
        "SELECT c.contract_id, p.name AS player_name, c.contract_type, c.counterparty, "
        "c.start_date, c.end_date, c.contract_status "
        "FROM contracts c JOIN players p ON p.player_id = c.player_id "
        "WHERE c.contract_status = ? AND c.end_date IS NOT NULL AND c.end_date <= ? "
        "ORDER BY c.end_date",
        (CONTRACT_ACTIVE, limit.isoformat()), db_path)
    if df.empty:
        df["days_left"] = pd.Series(dtype="int64")
        df["deadline_label"] = pd.Series(dtype="object")
        return df
    df["days_left"] = (pd.to_datetime(df["end_date"]) - pd.Timestamp(today)).dt.days
    df["deadline_label"] = df["days_left"].apply(
        lambda n: "기간 경과" if n < 0 else ("오늘 만료" if n == 0 else "만료 임박"))
    return df


# ------------------------------------------------------------- activities
def add_activity(data: dict, db_path=None) -> int:
    """활동을 기록하고, 후속 업무가 있으면 tasks에도 자동 등록한다."""
    clean = _clean(data, ACTIVITY_FIELDS)
    if not clean.get("player_id"):
        raise ValueError("관련 선수를 선택하세요.")
    if clean.get("activity_type") not in ACTIVITY_TYPES:
        raise ValueError("활동 유형을 선택하세요.")
    if not clean.get("activity_date"):
        raise ValueError("활동 날짜는 필수입니다.")
    if not clean.get("description"):
        raise ValueError("활동 내용을 입력하세요.")

    with connect(db_path) as conn:
        cursor = conn.execute(
            "INSERT INTO activities (" + ", ".join(clean) + ") VALUES (" +
            ", ".join("?" for _ in clean) + ")", list(clean.values()))
        activity_id = cursor.lastrowid
        if clean.get("next_action"):
            conn.execute(
                "INSERT INTO tasks (player_id, source_activity_id, title, due_date, priority, task_status, assigned_agent) "
                "VALUES (?, ?, ?, ?, '보통', '대기', ?)",
                (clean["player_id"], activity_id, clean["next_action"],
                 clean.get("next_action_date"), clean.get("assigned_agent")))
    return int(activity_id)


def delete_activity(activity_id: int, db_path=None) -> None:
    # 연결된 후속 업무는 보존하고 source_activity_id만 NULL로 만든다.
    _delete("activities", "activity_id", activity_id, db_path)


def list_activities(player_id: int | None = None, limit: int | None = None, db_path=None,
                    assigned_agent: str | None = None) -> pd.DataFrame:
    sql = ("SELECT a.activity_id, a.player_id, p.name AS player_name, a.activity_type, a.activity_date, "
           "a.description, a.assigned_agent, a.next_action, a.next_action_date "
           "FROM activities a JOIN players p ON p.player_id = a.player_id WHERE 1=1")
    params: list = []
    if player_id:
        sql += " AND a.player_id = ?"
        params.append(player_id)
    if assigned_agent:
        sql += " AND a.assigned_agent = ?"
        params.append(str(assigned_agent))
    sql += " ORDER BY a.activity_date DESC, a.activity_id DESC"
    if limit:
        sql += " LIMIT ?"
        params.append(limit)
    return _df(sql, params, db_path)


def upcoming_actions(today: date | None = None, limit: int = 5, db_path=None) -> pd.DataFrame:
    """v0.1 호환용: 기존 활동의 후속 업무 조회."""
    today = today or date.today()
    return _df(
        "SELECT p.name AS player_name, a.next_action, a.next_action_date, a.assigned_agent "
        "FROM activities a JOIN players p ON p.player_id = a.player_id "
        "WHERE a.next_action IS NOT NULL AND a.next_action_date >= ? "
        "ORDER BY a.next_action_date LIMIT ?", (today.isoformat(), limit), db_path)


# --------------------------------------------------------------------- tasks
def _validate_task(data: dict) -> None:
    if "title" in data and not data["title"]:
        raise ValueError("업무 제목은 필수입니다.")
    if data.get("priority") is not None and data["priority"] not in TASK_PRIORITIES:
        raise ValueError("알 수 없는 업무 우선순위입니다.")
    if data.get("task_status") is not None and data["task_status"] not in TASK_STATUSES:
        raise ValueError("알 수 없는 업무 상태입니다.")
    due = data.get("due_date")
    if due:
        try:
            date.fromisoformat(due)
        except (TypeError, ValueError):
            raise ValueError("업무 예정일은 YYYY-MM-DD 형식이어야 합니다.") from None


def add_task(data: dict, db_path=None) -> int:
    clean = _clean(data, TASK_FIELDS)
    if not clean.get("player_id"):
        raise ValueError("관련 선수를 선택하세요.")
    if not clean.get("title"):
        raise ValueError("업무 제목은 필수입니다.")
    clean.setdefault("priority", "보통")
    clean.setdefault("task_status", "대기")
    _validate_task(clean)
    return _insert("tasks", clean, db_path)


def update_task(task_id: int, data: dict, db_path=None) -> None:
    clean = _clean(data, TASK_FIELDS)
    _validate_task(clean)
    if not clean:
        return
    assignments = [f"{column} = ?" for column in clean]
    values = list(clean.values())
    if clean.get("task_status") == "완료":
        assignments.append("completed_at = COALESCE(completed_at, datetime('now', 'localtime'))")
    elif clean.get("task_status"):
        assignments.append("completed_at = NULL")
    with connect(db_path) as conn:
        row = conn.execute("SELECT source_activity_id FROM tasks WHERE task_id = ?", (task_id,)).fetchone()
        if row is None:
            raise ValueError("수정할 업무를 찾을 수 없습니다.")
        conn.execute(f"UPDATE tasks SET {', '.join(assignments)} WHERE task_id = ?", [*values, task_id])
        # v0.1 활동 기록에서 이관된 업무는 원본 후속 업무 텍스트도 함께 갱신한다.
        source_id = row["source_activity_id"]
        if source_id is not None:
            legacy_updates = {}
            if "title" in clean:
                legacy_updates["next_action"] = clean["title"]
            if "due_date" in clean:
                legacy_updates["next_action_date"] = clean["due_date"]
            if "assigned_agent" in clean:
                legacy_updates["assigned_agent"] = clean["assigned_agent"]
            if legacy_updates:
                sets = ", ".join(f"{column} = ?" for column in legacy_updates)
                conn.execute(f"UPDATE activities SET {sets} WHERE activity_id = ?",
                             [*legacy_updates.values(), source_id])


def complete_task(task_id: int, db_path=None) -> None:
    update_task(task_id, {"task_status": "완료"}, db_path)


def reopen_task(task_id: int, db_path=None) -> None:
    update_task(task_id, {"task_status": "대기"}, db_path)


def delete_task(task_id: int, db_path=None) -> None:
    """업무를 삭제한다. 활동 기록에서 자동 생성된 업무라면 원본 후속 업무 필드도 비운다."""
    with connect(db_path) as conn:
        row = conn.execute("SELECT source_activity_id FROM tasks WHERE task_id = ?", (task_id,)).fetchone()
        if row and row["source_activity_id"] is not None:
            conn.execute(
                "UPDATE activities SET next_action = NULL, next_action_date = NULL WHERE activity_id = ?",
                (row["source_activity_id"],))
        conn.execute("DELETE FROM tasks WHERE task_id = ?", (task_id,))


def get_task(task_id: int, db_path=None) -> dict | None:
    with connect(db_path) as conn:
        row = conn.execute(
            "SELECT t.*, p.name AS player_name FROM tasks t JOIN players p ON p.player_id = t.player_id "
            "WHERE t.task_id = ?", (task_id,)).fetchone()
    return dict(row) if row else None


def list_tasks(player_id: int | None = None, task_status: str | None = None,
               priority: str | None = None, due_bucket: str | None = None,
               today: date | None = None, limit: int | None = None, db_path=None,
               assigned_agent: str | None = None) -> pd.DataFrame:
    today = today or date.today()
    sql = ("SELECT t.task_id, t.player_id, t.source_activity_id, p.name AS player_name, t.title, t.description, t.due_date, "
           "t.priority, t.task_status, t.assigned_agent, t.created_at, t.completed_at "
           "FROM tasks t JOIN players p ON p.player_id = t.player_id WHERE 1=1")
    params: list = []
    if player_id:
        sql += " AND t.player_id = ?"
        params.append(player_id)
    if task_status:
        sql += " AND t.task_status = ?"
        params.append(task_status)
    if priority:
        sql += " AND t.priority = ?"
        params.append(priority)
    if assigned_agent:
        sql += " AND t.assigned_agent = ?"
        params.append(str(assigned_agent))
    if due_bucket == "기한 초과":
        sql += " AND t.due_date < ? AND t.task_status <> '완료'"
        params.append(today.isoformat())
    elif due_bucket == "오늘":
        sql += " AND t.due_date = ? AND t.task_status <> '완료'"
        params.append(today.isoformat())
    elif due_bucket == "7일 이내":
        sql += " AND t.due_date BETWEEN ? AND ? AND t.task_status <> '완료'"
        params.extend([today.isoformat(), (today + timedelta(days=7)).isoformat()])
    elif due_bucket == "30일 이내":
        sql += " AND t.due_date BETWEEN ? AND ? AND t.task_status <> '완료'"
        params.extend([today.isoformat(), (today + timedelta(days=30)).isoformat()])
    elif due_bucket == "기한 없음":
        sql += " AND t.due_date IS NULL AND t.task_status <> '완료'"
    elif due_bucket == "특정 날짜":
        sql += " AND t.due_date = ?"
        params.append(today.isoformat())
    sql += " ORDER BY CASE WHEN t.task_status = '완료' THEN 1 ELSE 0 END, "            "CASE WHEN t.due_date IS NULL THEN 1 ELSE 0 END, t.due_date, "            "CASE t.priority WHEN '높음' THEN 0 WHEN '보통' THEN 1 ELSE 2 END, t.task_id DESC"
    if limit:
        sql += " LIMIT ?"
        params.append(limit)
    return _df(sql, params, db_path)


def task_summary(today: date | None = None, db_path=None) -> dict[str, int]:
    today = today or date.today()
    with connect(db_path) as conn:
        counts = {row[0]: row[1] for row in conn.execute(
            "SELECT task_status, COUNT(*) FROM tasks GROUP BY task_status").fetchall()}
        overdue = conn.execute(
            "SELECT COUNT(*) FROM tasks WHERE task_status <> '완료' AND due_date < ?",
            (today.isoformat(),)).fetchone()[0]
        due_today = conn.execute(
            "SELECT COUNT(*) FROM tasks WHERE task_status <> '완료' AND due_date = ?",
            (today.isoformat(),)).fetchone()[0]
    return {
        "total": sum(counts.values()),
        "pending": counts.get("대기", 0),
        "in_progress": counts.get("진행 중", 0),
        "completed": counts.get("완료", 0),
        "on_hold": counts.get("보류", 0),
        "overdue": overdue,
        "due_today": due_today,
    }


def upcoming_tasks(today: date | None = None, limit: int = 5, db_path=None) -> pd.DataFrame:
    today = today or date.today()
    return _df(
        "SELECT t.task_id, t.player_id, p.name AS player_name, t.title, t.due_date, "
        "t.priority, t.task_status, t.assigned_agent "
        "FROM tasks t JOIN players p ON p.player_id = t.player_id "
        "WHERE t.task_status <> '완료' AND t.due_date >= ? "
        "ORDER BY t.due_date, CASE t.priority WHEN '높음' THEN 0 WHEN '보통' THEN 1 ELSE 2 END "
        "LIMIT ?", (today.isoformat(), limit), db_path)


# -------------------------------------------------------------- dashboard
def player_status_counts(db_path=None) -> dict[str, int]:
    """단순화된 선수 관리 상태별 인원 수를 반환한다."""
    with connect(db_path) as conn:
        rows = conn.execute("SELECT agency_status, COUNT(*) FROM players GROUP BY agency_status").fetchall()
    found = {r[0]: int(r[1]) for r in rows}
    return {status: found.get(status, 0) for status in PLAYER_STATUSES}


def dashboard_stats(today: date | None = None, db_path=None) -> dict:
    today = today or date.today()
    status_counts = player_status_counts(db_path)
    with connect(db_path) as conn:
        rows = conn.execute("SELECT contract_status, COUNT(*) FROM contracts GROUP BY contract_status").fetchall()
    found = {r[0]: r[1] for r in rows}
    expiring = expiring_contracts(today=today, db_path=db_path)
    deadlines = contract_deadlines(today=today, db_path=db_path)
    tasks = task_summary(today=today, db_path=db_path)
    return {
        "total_players": sum(status_counts.values()),
        "managed": status_counts[PLAYER_STATUS_ACTIVE],
        "closed": status_counts[PLAYER_STATUS_CLOSED],
        "status_counts": status_counts,
        "contract_counts": {s: found.get(s, 0) for s in CONTRACT_STATUSES},
        "expiring": expiring,
        "contract_deadlines": deadlines,
        "task_summary": tasks,
        "upcoming_tasks": upcoming_tasks(today=today, db_path=db_path),
        "recent_activities": list_activities(limit=5, db_path=db_path),
        "upcoming_actions": upcoming_actions(today=today, db_path=db_path),
    }


# ------------------------------------------------------- agency operations (v0.4)
AGENT_FIELDS = (
    "name", "email", "phone", "certification_body", "certification_id",
    "certification_status", "agent_status", "specialties", "notes", "portrait_key",
)
AGENT_CERTIFICATION_FIELDS = (
    "agent_id", "certification_name", "issuing_organization", "certification_number",
    "issued_at", "expires_at", "certification_status", "notes", "demo_code",
)
SPONSOR_FIELDS = ("company_name", "industry", "contact_name", "email", "phone", "website", "notes")
SPONSORSHIP_FIELDS = (
    "player_id", "sponsor_id", "deal_title", "deal_type", "start_date", "end_date",
    "deal_status", "deal_amount", "currency", "deliverables", "notes",
)


def _validate_agent(data: dict) -> None:
    from .constants import AGENT_CERTIFICATION_STATUSES, AGENT_STATUSES
    from .agent_portraits import AGENT_PORTRAIT_KEYS
    if not data.get("name"):
        raise ValueError("에이전트 이름은 필수입니다.")
    if data.get("certification_status") not in AGENT_CERTIFICATION_STATUSES:
        raise ValueError("인증 정보 상태를 선택하세요.")
    if data.get("agent_status") not in AGENT_STATUSES:
        raise ValueError("에이전트 활동 상태를 선택하세요.")
    if data.get("portrait_key") not in (None, *AGENT_PORTRAIT_KEYS):
        raise ValueError("등록된 에이전트 프로필 이미지를 선택하세요.")
    email = data.get("email")
    if email and ("@" not in email or email.startswith("@") or email.endswith("@")):
        raise ValueError("이메일 주소를 확인하세요.")


def add_agent(data: dict, db_path=None) -> int:
    """에이전트 디렉터리에 담당자를 등록한다."""
    from .agent_portraits import default_agent_portrait_key
    clean = _clean(data, AGENT_FIELDS)
    if not clean.get("portrait_key"):
        clean["portrait_key"] = default_agent_portrait_key(clean.get("name"))
    clean.setdefault("certification_status", "미등록")
    clean.setdefault("agent_status", "활동")
    _validate_agent(clean)
    try:
        return _insert("agents", clean, db_path)
    except sqlite3.IntegrityError as exc:
        raise ValueError("동일한 이름의 에이전트가 이미 등록되어 있습니다.") from exc


def update_agent(agent_id: int, data: dict, db_path=None) -> None:
    """에이전트 정보를 수정하고 이름 변경 시 기존 담당자 연결도 갱신한다."""
    clean = _clean(data, AGENT_FIELDS)
    _validate_agent(clean)
    with connect(db_path) as conn:
        row = conn.execute("SELECT name FROM agents WHERE agent_id = ?", (agent_id,)).fetchone()
        if row is None:
            raise ValueError("등록된 에이전트를 찾을 수 없습니다.")
        old_name = row["name"]
        new_name = clean.get("name", old_name)
        try:
            conn.execute(
                "UPDATE agents SET " + ", ".join(f"{k} = ?" for k in clean) + " WHERE agent_id = ?",
                [*clean.values(), agent_id],
            )
        except sqlite3.IntegrityError as exc:
            raise ValueError("동일한 이름의 에이전트가 이미 등록되어 있습니다.") from exc
        if new_name != old_name:
            # 기존 데이터는 문자열 담당자명을 사용하므로 이름 변경 시 관련 기록을 함께 갱신한다.
            for table in ("players", "activities", "tasks"):
                conn.execute(f"UPDATE {table} SET assigned_agent = ? WHERE assigned_agent = ?",
                             (new_name, old_name))


def agent_work_summary(agent_name: str, today: date | None = None, db_path=None) -> dict[str, int]:
    """담당자 이름으로 연결된 업무의 처리 현황을 실제 업무 데이터로 계산한다."""
    today = today or date.today()
    with connect(db_path) as conn:
        counts = {row[0]: row[1] for row in conn.execute(
            "SELECT task_status, COUNT(*) FROM tasks WHERE assigned_agent = ? GROUP BY task_status",
            (str(agent_name),)).fetchall()}
        overdue = conn.execute(
            "SELECT COUNT(*) FROM tasks WHERE assigned_agent = ? AND task_status <> '완료' AND due_date < ?",
            (str(agent_name), today.isoformat())).fetchone()[0]
    total = sum(counts.values())
    completed = counts.get("완료", 0)
    return {"total": total, "open": total - completed, "completed": completed, "overdue": overdue}


def get_agent(agent_id: int, db_path=None) -> dict | None:
    with connect(db_path) as conn:
        row = conn.execute("SELECT * FROM agents WHERE agent_id = ?", (agent_id,)).fetchone()
    return dict(row) if row else None


def list_agents(search: str = "", status: str | None = None, db_path=None) -> pd.DataFrame:
    sql = """SELECT a.*,
              (SELECT COUNT(*) FROM players p WHERE p.assigned_agent = a.name) AS player_count,
              (SELECT COUNT(*) FROM tasks t WHERE t.assigned_agent = a.name AND t.task_status <> '완료') AS open_task_count
              FROM agents a WHERE 1=1"""
    params: list = []
    if search.strip():
        like = f"%{search.strip()}%"
        sql += " AND (a.name LIKE ? OR a.specialties LIKE ? OR a.certification_body LIKE ?)"
        params.extend([like, like, like])
    if status:
        sql += " AND a.agent_status = ?"
        params.append(status)
    return _df(sql + " ORDER BY a.name COLLATE NOCASE", params, db_path)


def add_agent_certification(data: dict, db_path=None) -> int:
    """에이전트의 자격·인증 이력을 등록한다. 데모 자료는 demo_code로 중복을 방지한다."""
    clean = _clean(data, AGENT_CERTIFICATION_FIELDS)
    if not clean.get("agent_id"):
        raise ValueError("에이전트를 선택하세요.")
    if not clean.get("certification_name"):
        raise ValueError("자격 또는 인증 명칭을 입력하세요.")
    if not clean.get("issuing_organization"):
        raise ValueError("발급 기관을 입력하세요.")
    for field, label in (("issued_at", "취득일"), ("expires_at", "만료일")):
        value = clean.get(field)
        if value:
            try:
                date.fromisoformat(str(value))
            except ValueError:
                raise ValueError(f"{label}은 YYYY-MM-DD 형식이어야 합니다.") from None
    if clean.get("issued_at") and clean.get("expires_at") and clean["expires_at"] < clean["issued_at"]:
        raise ValueError("만료일은 취득일보다 빠를 수 없습니다.")
    with connect(db_path) as conn:
        if not conn.execute("SELECT 1 FROM agents WHERE agent_id = ?", (int(clean["agent_id"]),)).fetchone():
            raise ValueError("등록된 에이전트를 찾을 수 없습니다.")
        if clean.get("demo_code"):
            existing = conn.execute(
                "SELECT agent_certification_id FROM agent_certifications WHERE demo_code = ?",
                (clean["demo_code"],),
            ).fetchone()
            if existing:
                return int(existing["agent_certification_id"])
        cur = conn.execute(
            "INSERT INTO agent_certifications (" + ", ".join(clean) + ") VALUES ("
            + ", ".join("?" for _ in clean) + ")", list(clean.values())
        )
        return int(cur.lastrowid)


def list_agent_certifications(agent_id: int, db_path=None) -> pd.DataFrame:
    return _df(
        "SELECT * FROM agent_certifications WHERE agent_id = ? ORDER BY issued_at DESC, agent_certification_id DESC",
        (int(agent_id),), db_path,
    )


def delete_agent_certification(certification_id: int, db_path=None) -> None:
    _delete("agent_certifications", "agent_certification_id", int(certification_id), db_path)


def delete_agent(agent_id: int, db_path=None) -> None:
    """선수·활동·업무에 할당된 에이전트는 먼저 담당자를 변경해야 삭제할 수 있다."""
    with connect(db_path) as conn:
        row = conn.execute("SELECT name FROM agents WHERE agent_id = ?", (agent_id,)).fetchone()
        if row is None:
            return
        name = row["name"]
        refs = 0
        for table in ("players", "activities", "tasks"):
            refs += conn.execute(f"SELECT COUNT(*) FROM {table} WHERE assigned_agent = ?", (name,)).fetchone()[0]
        if refs:
            raise ValueError(f"'{name}' 에이전트는 선수·활동·업무 {refs}건에 연결되어 있습니다. 먼저 담당자를 변경하세요.")
        conn.execute("DELETE FROM agents WHERE agent_id = ?", (agent_id,))


def _validate_sponsor(data: dict) -> None:
    if not data.get("company_name"):
        raise ValueError("스폰서/기업명은 필수입니다.")
    email = data.get("email")
    if email and ("@" not in email or email.startswith("@") or email.endswith("@")):
        raise ValueError("이메일 주소를 확인하세요.")


def add_sponsor(data: dict, db_path=None) -> int:
    clean = _clean(data, SPONSOR_FIELDS)
    _validate_sponsor(clean)
    try:
        return _insert("sponsors", clean, db_path)
    except sqlite3.IntegrityError as exc:
        raise ValueError("동일한 스폰서/기업이 이미 등록되어 있습니다.") from exc


def update_sponsor(sponsor_id: int, data: dict, db_path=None) -> None:
    clean = _clean(data, SPONSOR_FIELDS)
    _validate_sponsor(clean)
    try:
        _update("sponsors", "sponsor_id", sponsor_id, clean, db_path)
    except sqlite3.IntegrityError as exc:
        raise ValueError("동일한 스폰서/기업이 이미 등록되어 있습니다.") from exc


def get_sponsor(sponsor_id: int, db_path=None) -> dict | None:
    with connect(db_path) as conn:
        row = conn.execute("SELECT * FROM sponsors WHERE sponsor_id = ?", (sponsor_id,)).fetchone()
    return dict(row) if row else None


def list_sponsors(search: str = "", db_path=None) -> pd.DataFrame:
    sql = """SELECT s.*,
              (SELECT COUNT(*) FROM sponsorship_deals d WHERE d.sponsor_id = s.sponsor_id) AS deal_count
              FROM sponsors s WHERE 1=1"""
    params: list = []
    if search.strip():
        like = f"%{search.strip()}%"
        sql += " AND (s.company_name LIKE ? OR s.industry LIKE ? OR s.contact_name LIKE ?)"
        params.extend([like, like, like])
    return _df(sql + " ORDER BY s.company_name COLLATE NOCASE", params, db_path)


def delete_sponsor(sponsor_id: int, db_path=None) -> None:
    with connect(db_path) as conn:
        count = conn.execute("SELECT COUNT(*) FROM sponsorship_deals WHERE sponsor_id = ?",
                             (sponsor_id,)).fetchone()[0]
        if count:
            raise ValueError(f"이 스폰서에 연결된 광고·후원 계약이 {count}건 있습니다. 계약을 먼저 정리하세요.")
        conn.execute("DELETE FROM sponsors WHERE sponsor_id = ?", (sponsor_id,))


def _validate_sponsorship(data: dict) -> None:
    from .constants import SPONSORSHIP_STATUSES, SPONSORSHIP_TYPES
    if not data.get("player_id"):
        raise ValueError("계약 대상 선수를 선택하세요.")
    if not data.get("sponsor_id"):
        raise ValueError("스폰서/기업을 선택하세요.")
    if not data.get("deal_title"):
        raise ValueError("계약명을 입력하세요.")
    if data.get("deal_type") not in SPONSORSHIP_TYPES:
        raise ValueError("광고·후원 유형을 선택하세요.")
    if data.get("deal_status") not in SPONSORSHIP_STATUSES:
        raise ValueError("계약 상태를 선택하세요.")
    start, end = data.get("start_date"), data.get("end_date")
    for label, value in (("시작일", start), ("종료일", end)):
        if value:
            try:
                date.fromisoformat(value)
            except (TypeError, ValueError):
                raise ValueError(f"{label}은 YYYY-MM-DD 형식이어야 합니다.") from None
    if start and end and end < start:
        raise ValueError("계약 종료일은 시작일보다 빠를 수 없습니다.")
    amount = data.get("deal_amount")
    if amount is not None and float(amount) < 0:
        raise ValueError("계약 금액은 0 이상이어야 합니다.")


def add_sponsorship_deal(data: dict, db_path=None) -> int:
    clean = _clean(data, SPONSORSHIP_FIELDS)
    clean.setdefault("deal_status", "제안")
    _validate_sponsorship(clean)
    try:
        return _insert("sponsorship_deals", clean, db_path)
    except sqlite3.IntegrityError as exc:
        raise ValueError("선수 또는 스폰서 정보가 올바르지 않습니다.") from exc


def update_sponsorship_deal(deal_id: int, data: dict, db_path=None) -> None:
    clean = _clean(data, SPONSORSHIP_FIELDS)
    _validate_sponsorship(clean)
    try:
        _update("sponsorship_deals", "deal_id", deal_id, clean, db_path)
    except sqlite3.IntegrityError as exc:
        raise ValueError("선수 또는 스폰서 정보가 올바르지 않습니다.") from exc


def get_sponsorship_deal(deal_id: int, db_path=None) -> dict | None:
    with connect(db_path) as conn:
        row = conn.execute("SELECT * FROM sponsorship_deals WHERE deal_id = ?", (deal_id,)).fetchone()
    return dict(row) if row else None


def list_sponsorship_deals(player_id: int | None = None, sponsor_id: int | None = None,
                           status: str | None = None, db_path=None) -> pd.DataFrame:
    sql = """SELECT d.*, p.name AS player_name, p.portrait_key,
              s.company_name AS sponsor_name, s.industry AS sponsor_industry
              FROM sponsorship_deals d
              JOIN players p ON p.player_id = d.player_id
              JOIN sponsors s ON s.sponsor_id = d.sponsor_id WHERE 1=1"""
    params: list = []
    if player_id:
        sql += " AND d.player_id = ?"
        params.append(player_id)
    if sponsor_id:
        sql += " AND d.sponsor_id = ?"
        params.append(sponsor_id)
    if status:
        sql += " AND d.deal_status = ?"
        params.append(status)
    return _df(sql + " ORDER BY d.end_date IS NULL, d.end_date, d.deal_id DESC", params, db_path)


def delete_sponsorship_deal(deal_id: int, db_path=None) -> None:
    _delete("sponsorship_deals", "deal_id", deal_id, db_path)


def sponsorship_summary(db_path=None) -> dict:
    """스폰서십 현황과 통화별 체결 금액 합계를 제공한다. 통화별 금액은 합산하지 않는다."""
    with connect(db_path) as conn:
        sponsors = conn.execute("SELECT COUNT(*) FROM sponsors").fetchone()[0]
        deals = conn.execute("SELECT deal_status, COUNT(*) AS n FROM sponsorship_deals GROUP BY deal_status").fetchall()
        totals = conn.execute(
            "SELECT currency, SUM(deal_amount) AS total FROM sponsorship_deals "
            "WHERE deal_status IN ('체결', '완료') AND deal_amount IS NOT NULL GROUP BY currency"
        ).fetchall()
    from .constants import SPONSORSHIP_STATUSES
    status_counts = {r["deal_status"]: r["n"] for r in deals}
    return {
        "sponsor_count": sponsors,
        "deal_counts": {status: status_counts.get(status, 0) for status in SPONSORSHIP_STATUSES},
        "totals_by_currency": {r["currency"] or "통화 미지정": float(r["total"] or 0) for r in totals},
    }


# ------------------------------------------------------ player valuation
COMPARABLE_FIELDS = (
    "dataset_code", "comparable_label", "league", "season_year", "role_group",
    "contract_type", "contract_years", "annual_value", "currency", "data_status",
    "source_name", "source_url", "player_name", "team_name", "source_type",
    "amount_basis", "external_id", "source_retrieved_at", "reference_player_id",
    "reference_stat_id", "notes",
)
VALUATION_FIELDS = (
    "player_id", "stat_id", "league", "season_year", "record_type", "role_group",
    "estimate_low", "estimate_base", "estimate_high", "currency", "comparable_count",
    "performance_percentile", "confidence_label", "evidence_label", "method_version",
    "method_notes", "comparable_ids_json", "comparables_snapshot_json",
)


def _validate_comparable(data: dict, db_path=None) -> None:
    if not data.get("comparable_label"):
        raise ValueError("비교 계약 자료의 이름은 필수입니다.")
    currency_by_league = {
        "KBO": "KRW", "NPB": "JPY", "MLB": "USD",
        "아마추어": "KRW", "독립리그": "KRW",
    }
    if data.get("league") not in currency_by_league:
        raise ValueError("지원되는 리그는 KBO, NPB, MLB, 아마추어, 독립리그입니다.")
    if data.get("role_group") not in {"타자", "선발 투수", "구원 투수", "투수(역할 미확인)"}:
        raise ValueError("비교 대상 역할을 선택하세요.")
    if data.get("currency") != currency_by_league[data["league"]]:
        raise ValueError("리그에 맞는 통화를 선택하세요. KBO=KRW, NPB=JPY, MLB=USD, 아마추어·독립리그=KRW")
    try:
        year = int(data.get("season_year"))
        years = int(data.get("contract_years", 1))
        amount = float(data.get("annual_value"))
    except (TypeError, ValueError):
        raise ValueError("계약 시즌, 기간, 연간 금액은 숫자로 입력하세요.") from None
    if not 1900 <= year <= 2100:
        raise ValueError("계약 시즌은 1900~2100 범위로 입력하세요.")
    if not 1 <= years <= 15:
        raise ValueError("계약 기간은 1~15년으로 입력하세요.")
    if amount <= 0:
        raise ValueError("연간 계약 금액은 0보다 커야 합니다.")
    if data.get("data_status") not in {"시뮬레이션", "출처 확인", "확인 필요"}:
        raise ValueError("자료 상태를 선택하세요.")
    if data.get("data_status") == "출처 확인":
        if not data.get("source_name") or not data.get("source_url"):
            raise ValueError("출처 확인 자료에는 출처명과 URL을 모두 입력해야 합니다.")
        if not str(data["source_url"]).lower().startswith(("https://", "http://")):
            raise ValueError("출처 URL은 http:// 또는 https://로 시작해야 합니다.")
    reference_player_id = data.get("reference_player_id")
    reference_stat_id = data.get("reference_stat_id")
    if reference_stat_id and not reference_player_id:
        raise ValueError("시즌 기록을 연결하려면 대상 선수도 지정해야 합니다.")
    if reference_player_id:
        with connect(db_path) as conn:
            player = conn.execute("SELECT player_id FROM players WHERE player_id = ?", (int(reference_player_id),)).fetchone()
            if player is None:
                raise ValueError("연결할 선수를 찾을 수 없습니다.")
            if reference_stat_id:
                stat = conn.execute(
                    "SELECT player_id FROM player_season_stats WHERE stat_id = ?", (int(reference_stat_id),)
                ).fetchone()
                if stat is None or int(stat["player_id"]) != int(reference_player_id):
                    raise ValueError("연결한 시즌 기록이 대상 선수의 기록과 일치하지 않습니다.")


def add_contract_comparable(data: dict, db_path=None) -> int:
    clean = _clean(data, COMPARABLE_FIELDS)
    clean.setdefault("contract_type", "선수-구단 계약")
    clean.setdefault("contract_years", 1)
    clean.setdefault("data_status", "확인 필요")
    _validate_comparable(clean, db_path)
    return _insert("contract_comparables", clean, db_path)


def upsert_contract_comparable(data: dict, db_path=None) -> int:
    """dataset_code가 같으면 외부 데이터 갱신, 없으면 새 비교자료를 등록한다."""
    clean = _clean(data, COMPARABLE_FIELDS)
    clean.setdefault("contract_type", "선수-구단 계약")
    clean.setdefault("contract_years", 1)
    clean.setdefault("data_status", "확인 필요")
    clean.setdefault("source_type", "수동 등록")
    clean.setdefault("amount_basis", "연간 기본 연봉")
    _validate_comparable(clean, db_path)
    dataset_code = clean.get("dataset_code")
    if dataset_code:
        with connect(db_path) as conn:
            row = conn.execute(
                "SELECT comparable_id FROM contract_comparables WHERE dataset_code = ?",
                (dataset_code,),
            ).fetchone()
        if row:
            comparable_id = int(row["comparable_id"])
            _update("contract_comparables", "comparable_id", comparable_id, clean, db_path)
            return comparable_id
    return _insert("contract_comparables", clean, db_path)


def update_contract_comparable(comparable_id: int, data: dict, db_path=None) -> None:
    current = get_contract_comparable(comparable_id, db_path)
    if current is None:
        raise ValueError("존재하지 않는 계약 비교자료입니다.")
    merged = {**current, **_clean(data, COMPARABLE_FIELDS)}
    _validate_comparable(merged, db_path)
    clean = _clean(merged, COMPARABLE_FIELDS)
    _update("contract_comparables", "comparable_id", comparable_id, clean, db_path)


def delete_contract_comparable(comparable_id: int, db_path=None) -> None:
    _delete("contract_comparables", "comparable_id", comparable_id, db_path)


def get_contract_comparable(comparable_id: int, db_path=None) -> dict | None:
    with connect(db_path) as conn:
        row = conn.execute(
            "SELECT * FROM contract_comparables WHERE comparable_id = ?", (comparable_id,)
        ).fetchone()
    return dict(row) if row else None


def list_contract_comparables(
    league: str | None = None,
    role_group: str | None = None,
    season_from: int | None = None,
    season_to: int | None = None,
    db_path=None,
) -> pd.DataFrame:
    sql = ("SELECT c.*, p.name AS reference_player_name "
           "FROM contract_comparables c "
           "LEFT JOIN players p ON p.player_id = c.reference_player_id WHERE 1=1")
    params: list = []
    if league:
        sql += " AND c.league = ?"
        params.append(league)
    if role_group:
        sql += " AND c.role_group = ?"
        params.append(role_group)
    if season_from is not None:
        sql += " AND c.season_year >= ?"
        params.append(int(season_from))
    if season_to is not None:
        sql += " AND c.season_year <= ?"
        params.append(int(season_to))
    return _df(sql + " ORDER BY c.season_year DESC, c.league, c.role_group, c.annual_value", params, db_path)


def get_player_demo_comparable(player_id: int, db_path=None) -> dict | None:
    """선수에게 1:1로 연결된 v0.8.4 데모 비교자료를 반환한다."""
    with connect(db_path) as conn:
        row = conn.execute(
            """SELECT c.*, p.name AS reference_player_name, s.season_year AS reference_season_year,
                      s.record_type AS reference_record_type, s.team AS reference_team
               FROM contract_comparables c
               LEFT JOIN players p ON p.player_id = c.reference_player_id
               LEFT JOIN player_season_stats s ON s.stat_id = c.reference_stat_id
               WHERE c.reference_player_id = ? AND c.dataset_code LIKE 'DEMO-PLAYER-V084-%'
               ORDER BY c.comparable_id DESC LIMIT 1""",
            (int(player_id),),
        ).fetchone()
    return dict(row) if row else None


def save_player_valuation_review(data: dict, db_path=None) -> int:
    allowed = ("valuation_id", "provider", "model", "review_markdown", "evidence_json")
    clean = _clean(data, allowed)
    if any(not clean.get(key) for key in allowed):
        raise ValueError("AI 가치평가 검토를 저장하는 데 필요한 정보가 부족합니다.")
    with connect(db_path) as conn:
        exists = conn.execute(
            "SELECT 1 FROM player_valuations WHERE valuation_id = ?", (int(clean["valuation_id"]),)
        ).fetchone()
    if not exists:
        raise ValueError("연결할 가치평가 기록이 없습니다.")
    return _insert("player_valuation_reviews", clean, db_path)


def list_player_valuation_reviews(valuation_id: int, db_path=None) -> pd.DataFrame:
    return _df(
        "SELECT * FROM player_valuation_reviews WHERE valuation_id = ? ORDER BY created_at DESC, review_id DESC",
        (int(valuation_id),), db_path,
    )


def save_player_valuation(data: dict, db_path=None) -> int:
    clean = _clean(data, VALUATION_FIELDS)
    required = ("player_id", "league", "season_year", "record_type", "role_group", "currency")
    if any(clean.get(key) in (None, "") for key in required):
        raise ValueError("선수 가치평가 저장에 필요한 정보가 부족합니다.")
    for key in ("estimate_low", "estimate_base", "estimate_high"):
        if clean.get(key) is None or float(clean[key]) <= 0:
            raise ValueError("가치평가 금액은 0보다 커야 합니다.")
    if not (float(clean["estimate_low"]) <= float(clean["estimate_base"]) <= float(clean["estimate_high"])):
        raise ValueError("추정 하한·기준·상한 금액의 순서가 올바르지 않습니다.")
    return _insert("player_valuations", clean, db_path)


def list_player_valuations(player_id: int | None = None, db_path=None) -> pd.DataFrame:
    sql = (
        "SELECT v.*, p.name AS player_name FROM player_valuations v "
        "JOIN players p ON p.player_id = v.player_id WHERE 1=1"
    )
    params: list = []
    if player_id is not None:
        sql += " AND v.player_id = ?"
        params.append(int(player_id))
    return _df(sql + " ORDER BY v.created_at DESC, v.valuation_id DESC", params, db_path)


# --------------------------------------------------------- AI player reports
AI_PLAYER_REPORT_FIELDS = (
    "player_id", "stat_id", "provider", "model", "report_title", "report_markdown",
    "evidence_json", "negotiation_json",
)


def save_ai_player_report(data: dict, db_path=None) -> int:
    """AI 보고서 본문과 생성 시점의 근거 데이터를 함께 보관한다. API 키는 저장하지 않는다."""
    clean = _clean(data, AI_PLAYER_REPORT_FIELDS)
    if not clean.get("player_id") or not clean.get("provider") or not clean.get("model"):
        raise ValueError("보고서 저장에 필요한 선수·제공자·모델 정보가 부족합니다.")
    if clean["provider"] not in {"Gemini", "Groq"}:
        raise ValueError("AI 제공자는 Gemini 또는 Groq여야 합니다.")
    if not clean.get("report_title") or not clean.get("report_markdown"):
        raise ValueError("보고서 제목과 본문은 필수입니다.")
    if not clean.get("evidence_json"):
        raise ValueError("보고서 작성 근거가 없습니다.")
    return _insert("ai_player_reports", clean, db_path)


def get_ai_player_report(report_id: int, db_path=None) -> dict | None:
    with connect(db_path) as conn:
        row = conn.execute(
            "SELECT r.*, p.name AS player_name FROM ai_player_reports r "
            "JOIN players p ON p.player_id = r.player_id WHERE r.report_id = ?",
            (int(report_id),),
        ).fetchone()
    return dict(row) if row else None


def list_ai_player_reports(player_id: int | None = None, limit: int = 100, db_path=None) -> pd.DataFrame:
    sql = (
        "SELECT r.report_id, r.player_id, p.name AS player_name, r.stat_id, r.provider, r.model, "
        "r.report_title, r.created_at FROM ai_player_reports r "
        "JOIN players p ON p.player_id = r.player_id WHERE 1=1"
    )
    params: list = []
    if player_id is not None:
        sql += " AND r.player_id = ?"
        params.append(int(player_id))
    sql += " ORDER BY r.created_at DESC, r.report_id DESC LIMIT ?"
    params.append(max(1, min(int(limit), 500)))
    return _df(sql, params, db_path)


def delete_ai_player_report(report_id: int, db_path=None) -> None:
    _delete("ai_player_reports", "report_id", int(report_id), db_path)
