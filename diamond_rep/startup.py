"""앱 최초 실행 및 버전 업그레이드 시 CRM 데모 데이터를 안전하게 보완한다."""
from __future__ import annotations

from .db import connect, init_db
from .seed import restore_original_demo_players
from .seed_v084 import seed_v084_demo_data
from .seed_v086 import seed_v086_player_stats
from .seed_v087 import seed_v087_demo_data
from .league_average_seed import seed_annual_league_averages

INITIAL_DEMO_SEED_KEY = "initial_demo_seed_v1"


def initialize_app_data(db_path=None) -> dict[str, int | bool]:
    """DB를 준비하고 기본/확장 데모 자료를 각각 최초 1회 등록한다.

    - 새 DB에서는 기존 기본 선수 8명과 기본 CRM 시연 자료를 먼저 등록한다.
    - 기존 DB에서는 사용자 데이터를 덮어쓰지 않고 기본 시드가 누락된 경우만 보완한다.
    - v0.8.4 확장 시드와 v0.8.6 선수 성적 시드는 각각 별도 완료 표식으로 한 번만 추가한다.
    - 사용자가 이후 시연 자료를 삭제해도 앱을 다시 열 때 자동 복원하지 않는다.
    """
    init_db(db_path)

    with connect(db_path) as conn:
        seeded = conn.execute(
            "SELECT meta_value FROM app_metadata WHERE meta_key = ?",
            (INITIAL_DEMO_SEED_KEY,),
        ).fetchone()

    if seeded is None:
        base_counts = restore_original_demo_players(db_path)
        with connect(db_path) as conn:
            conn.execute(
                "INSERT OR IGNORE INTO app_metadata (meta_key, meta_value) VALUES (?, ?)",
                (INITIAL_DEMO_SEED_KEY, "completed"),
            )
        already_initialized = False
    else:
        base_counts = {
            "created_players": 0, "existing_players": 0, "created_stats": 0,
            "created_contracts": 0, "created_activities": 0,
            "created_sponsorship_deals": 0,
        }
        already_initialized = True

    enrichment = seed_v084_demo_data(db_path)
    player_stats_v086 = seed_v086_player_stats(db_path)
    player_value_v087 = seed_v087_demo_data(db_path)
    annual_average_rows = seed_annual_league_averages(db_path)
    return {
        "already_initialized": already_initialized and bool(enrichment.get("already_initialized")),
        **base_counts,
        **{key: value for key, value in enrichment.items() if key != "already_initialized"},
        "created_v086_stats": int(player_stats_v086.get("created_stats", 0)),
        "updated_v086_roster_status": int(player_stats_v086.get("updated_roster_status", 0)),
        **{key: value for key, value in player_value_v087.items() if key != "already_seeded_v087"},
        "seeded_annual_average_rows": int(annual_average_rows),
    }
