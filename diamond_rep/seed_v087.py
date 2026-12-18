"""v0.8.7 데모 리그 수정 및 전체 분석 대상 선수의 계약 비교자료 시드."""
from __future__ import annotations

from . import repository as repo
from .analysis_roster import ANALYSIS_ROSTER_NAMES
from .db import connect
from .valuation import LEAGUE_CURRENCY, infer_role_group

V087_SEED_KEY = "v087_mlb_league_and_all_player_valuation_seeded"

# league/role 별 3개 연간 가상 계약 금액. 실제 선수나 구단의 계약 사례가 아니다.
_BASELINES = {
    ("KBO", "타자"): ("KRW", (350_000_000, 550_000_000, 850_000_000)),
    ("KBO", "선발 투수"): ("KRW", (300_000_000, 500_000_000, 800_000_000)),
    ("KBO", "투수(역할 미확인)"): ("KRW", (150_000_000, 250_000_000, 400_000_000)),
    ("MLB", "타자"): ("USD", (800_000, 1_500_000, 3_000_000)),
    ("아마추어", "타자"): ("KRW", (40_000_000, 80_000_000, 120_000_000)),
    ("독립리그", "타자"): ("KRW", (60_000_000, 100_000_000, 160_000_000)),
}


def _money_from_stats(stat: dict, league: str) -> int:
    """선수별 시즌 성적을 입력값으로 사용하는 단순 데모 산식."""
    if stat.get("record_type") == "타자":
        ops = float(stat.get("ops") or 0.0)
        hr = float(stat.get("home_runs") or 0.0)
        pa = float(stat.get("plate_appearances") or 0.0)
        base = 100_000_000 + max(0.0, min(1.5, ops)) * 180_000_000
        base += min(60.0, max(0.0, hr)) * 800_000
        base += min(650.0, max(0.0, pa)) * 60_000
    else:
        era = float(stat.get("era") or 5.0)
        innings = float(stat.get("innings_pitched") or 0.0)
        strikeouts = float(stat.get("pitch_strikeouts") or 0.0)
        base = 120_000_000 + max(0.0, min(5.5, 5.5 - era)) * 30_000_000
        base += min(220.0, max(0.0, innings)) * 500_000
        base += min(250.0, max(0.0, strikeouts)) * 200_000

    # 리그별 숫자 단위는 데모 표시용이다. 시장 환율이나 실제 연봉 환산이 아니다.
    scale = {"KBO": 1.0, "MLB": 0.01, "아마추어": 0.45, "독립리그": 0.60}.get(league, 1.0)
    currency = LEAGUE_CURRENCY[league]
    unit = {"KRW": 5_000_000, "JPY": 500_000, "USD": 50_000}[currency]
    return int(round((base * scale) / unit) * unit)


def _update_marcus_league(db_path=None) -> int:
    """Marcus Lee를 MLB 데모 소속으로 정리하고 v0.8.6 가상 성적 리그도 함께 변경한다."""
    with connect(db_path) as conn:
        row = conn.execute(
            """SELECT player_id FROM players
               WHERE name='Marcus Lee' AND COALESCE(synthetic_code,'') LIKE 'SEED-DEMO-%'
               ORDER BY player_id LIMIT 1"""
        ).fetchone()
        if not row:
            return 0
        player_id = int(row["player_id"])
        changed = conn.execute(
            """UPDATE players SET league='MLB', current_team='MLB 소속 구단 (가상)'
               WHERE player_id=? AND (COALESCE(league,'')<>'MLB' OR COALESCE(current_team,'')<>'MLB 소속 구단 (가상)')""",
            (player_id,),
        ).rowcount
        conn.execute(
            """UPDATE player_season_stats
               SET league='MLB', team='MLB 소속 구단 (가상)',
                   notes=CASE WHEN notes LIKE '%v0.8.7%' THEN notes
                              ELSE COALESCE(notes,'') || ' · v0.8.7에서 MLB 소속으로 정리한 가상 데모 기록'
                         END
               WHERE player_id=? AND data_source='demo_seed_v086'""",
            (player_id,),
        )
        return int(changed)


def _ensure_player_linked_comparables(db_path=None) -> tuple[int, int]:
    players_frame = repo.list_players(db_path=db_path)
    if players_frame.empty:
        return 0, 0
    players_by_name = {str(row["name"]): row.to_dict() for _, row in players_frame.iterrows()}
    created = 0
    missing_stats = 0
    for name in ANALYSIS_ROSTER_NAMES:
        player = players_by_name.get(name)
        if not player:
            continue
        player_id = int(player["player_id"])
        dataset_code = f"DEMO-PLAYER-V084-{player_id:06d}"
        with connect(db_path) as conn:
            exists = conn.execute(
                "SELECT comparable_id FROM contract_comparables WHERE dataset_code=?", (dataset_code,)
            ).fetchone()
        if exists:
            continue
        stats = repo.list_season_stats(player_id=player_id, db_path=db_path)
        if stats.empty:
            missing_stats += 1
            continue
        stat = stats.sort_values(["season_year", "stat_id"], ascending=[False, False]).iloc[0].to_dict()
        league = str(stat.get("league") or player.get("league") or "")
        currency = LEAGUE_CURRENCY.get(league)
        if not currency:
            missing_stats += 1
            continue
        role_group = infer_role_group(player, str(stat.get("record_type")))
        if stat.get("record_type") == "타자":
            detail = (
                f"타율 {float(stat.get('avg') or 0):.3f}, OPS {float(stat.get('ops') or 0):.3f}, "
                f"홈런 {int(stat.get('home_runs') or 0)}개, PA {int(stat.get('plate_appearances') or 0)}"
            )
        else:
            detail = (
                f"ERA {float(stat.get('era') or 0):.2f}, 이닝 {stat.get('innings_pitched') or '-'}, "
                f"탈삼진 {int(stat.get('pitch_strikeouts') or 0)}개"
            )
        repo.add_contract_comparable({
            "dataset_code": dataset_code,
            "comparable_label": f"{name} · {int(stat['season_year'])}시즌 기록 연계 1:1 가상 비교자료",
            "league": league,
            "season_year": int(stat["season_year"]),
            "role_group": role_group,
            "contract_type": "선수-구단 계약(가상 시뮬레이션)",
            "contract_years": 2,
            "annual_value": _money_from_stats(stat, league),
            "currency": currency,
            "data_status": "시뮬레이션",
            "source_name": "BATTERY v0.8.7 선수별 데모 산식",
            "player_name": name,
            "team_name": str(stat.get("team") or player.get("current_team") or ""),
            "source_type": "선수별 1:1 가상 매칭",
            "amount_basis": "연간 기본 연봉",
            "reference_player_id": player_id,
            "reference_stat_id": int(stat["stat_id"]),
            "notes": (
                f"{name}의 {int(stat['season_year'])}시즌 성적({detail})을 입력값으로 생성한 가상 자료입니다. "
                "금액은 기능 시연을 위한 임의 산식이며 실제 계약·연봉·시장 가격·환율을 나타내지 않습니다."
            ),
        }, db_path)
        created += 1
    return created, missing_stats


def _ensure_group_comparables(db_path=None) -> int:
    players_frame = repo.list_players(db_path=db_path)
    if players_frame.empty:
        return 0
    roster = players_frame.loc[players_frame["name"].astype(str).isin(ANALYSIS_ROSTER_NAMES)]
    groups: set[tuple[str, str]] = set()
    for _, player in roster.iterrows():
        stats = repo.list_season_stats(player_id=int(player["player_id"]), db_path=db_path)
        if stats.empty:
            continue
        latest = stats.sort_values(["season_year", "stat_id"], ascending=[False, False]).iloc[0]
        league = str(latest.get("league") or player.get("league") or "")
        role = infer_role_group(player.to_dict(), str(latest.get("record_type")))
        if (league, role) in _BASELINES:
            groups.add((league, role))

    inserted = 0
    for league, role in sorted(groups):
        currency, amounts = _BASELINES[(league, role)]
        if LEAGUE_CURRENCY.get(league) != currency:
            continue
        for year in (2024, 2025, 2026):
            for index, amount in enumerate(amounts, start=1):
                dataset_code = f"DEMO-V087-{league}-{role.replace(' ', '').replace('(', '').replace(')', '')}-{year}-{index:02d}"
                with connect(db_path) as conn:
                    exists = conn.execute(
                        "SELECT 1 FROM contract_comparables WHERE dataset_code=?", (dataset_code,)
                    ).fetchone()
                if exists:
                    continue
                repo.add_contract_comparable({
                    "dataset_code": dataset_code,
                    "comparable_label": f"{league} {role} {year}시즌 가상 계약 비교자료 {index}",
                    "league": league,
                    "season_year": year,
                    "role_group": role,
                    "contract_type": "선수-구단 계약(가상 시뮬레이션)",
                    "contract_years": index,
                    "annual_value": amount,
                    "currency": currency,
                    "data_status": "시뮬레이션",
                    "source_name": "BATTERY v0.8.7 가상 계약 비교자료",
                    "source_type": "자동 생성 데모 자료",
                    "amount_basis": "연간 기본 연봉",
                    "notes": (
                        "선수 분석 및 예상 계약 가치 화면의 동작을 확인하기 위한 임의의 가상 비교자료입니다. "
                        "실제 선수·구단·계약·시장 가격·연봉 분포를 나타내지 않습니다."
                    ),
                }, db_path)
                inserted += 1
    return inserted


def seed_v087_demo_data(db_path=None) -> dict[str, int | bool]:
    """Marcus Lee MLB 표기와 8명 전체의 계약가치 데모자료를 한 번 보강한다."""
    with connect(db_path) as conn:
        done = conn.execute(
            "SELECT 1 FROM app_metadata WHERE meta_key=?", (V087_SEED_KEY,)
        ).fetchone()
    if done:
        return {
            "already_seeded_v087": True, "updated_marcus_league": 0,
            "created_player_comparables_v087": 0, "created_group_comparables_v087": 0,
            "players_missing_v087_comparable": 0,
        }

    updated_marcus = _update_marcus_league(db_path)
    created_player_comps, missing = _ensure_player_linked_comparables(db_path)
    created_group_comps = _ensure_group_comparables(db_path)
    with connect(db_path) as conn:
        conn.execute(
            "INSERT OR IGNORE INTO app_metadata (meta_key, meta_value) VALUES (?, ?)",
            (V087_SEED_KEY, "completed"),
        )
    return {
        "already_seeded_v087": False,
        "updated_marcus_league": updated_marcus,
        "created_player_comparables_v087": created_player_comps,
        "created_group_comparables_v087": created_group_comps,
        "players_missing_v087_comparable": missing,
    }
