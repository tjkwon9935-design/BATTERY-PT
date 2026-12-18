"""v0.8.6: 분석 대상 기본 선수 3명의 누락 시즌 성적을 보강한다."""
from __future__ import annotations

from . import repository as repo
from .db import connect

V086_STATS_SEED_KEY = "v086_target_player_stats_seeded"

# 2025·2026 시즌 시연 기록. 실제 선수·리그 공식 기록이 아닌 포트폴리오용 가상 데이터.
STAT_SEEDS = {
    "조민석": [
        dict(season_year=2025, league="아마추어", team="○○대학교", record_type="타자",
             games=52, plate_appearances=208, at_bats=183, hits=56, doubles=13, triples=1,
             home_runs=9, rbi=39, walks=20, strikeouts=44, stolen_bases=2,
             hit_by_pitch=2, sacrifice_flies=3, sacrifice_hits=0,
             avg=0.306, obp=0.375, slg=0.536, ops=0.911),
        dict(season_year=2026, league="아마추어", team="○○대학교", record_type="타자",
             games=55, plate_appearances=232, at_bats=202, hits=67, doubles=17, triples=2,
             home_runs=12, rbi=48, walks=23, strikeouts=48, stolen_bases=3,
             hit_by_pitch=3, sacrifice_flies=4, sacrifice_hits=0,
             avg=0.332, obp=0.401, slg=0.614, ops=1.015),
    ],
    "Marcus Lee": [
        dict(season_year=2025, league="마이너리그", team="퍼시픽 오션스 (가상)", record_type="타자",
             games=118, plate_appearances=490, at_bats=432, hits=116, doubles=25, triples=2,
             home_runs=17, rbi=64, walks=48, strikeouts=103, stolen_bases=5,
             hit_by_pitch=4, sacrifice_flies=6, sacrifice_hits=0,
             avg=0.269, obp=0.343, slg=0.454, ops=0.797),
        dict(season_year=2026, league="마이너리그", team="퍼시픽 오션스 (가상)", record_type="타자",
             games=126, plate_appearances=532, at_bats=463, hits=134, doubles=29, triples=3,
             home_runs=24, rbi=82, walks=55, strikeouts=96, stolen_bases=7,
             hit_by_pitch=5, sacrifice_flies=9, sacrifice_hits=0,
             avg=0.289, obp=0.365, slg=0.521, ops=0.886),
    ],
    "문성우": [
        dict(season_year=2025, league="독립리그", team="독립 야구단 (가상)", record_type="타자",
             games=96, plate_appearances=390, at_bats=343, hits=101, doubles=16, triples=4,
             home_runs=6, rbi=42, walks=38, strikeouts=62, stolen_bases=14,
             hit_by_pitch=4, sacrifice_flies=5, sacrifice_hits=0,
             avg=0.294, obp=0.367, slg=0.417, ops=0.784),
        dict(season_year=2026, league="독립리그", team="독립 야구단 (가상)", record_type="타자",
             games=104, plate_appearances=436, at_bats=380, hits=119, doubles=21, triples=5,
             home_runs=9, rbi=55, walks=44, strikeouts=68, stolen_bases=19,
             hit_by_pitch=5, sacrifice_flies=7, sacrifice_hits=0,
             avg=0.313, obp=0.385, slg=0.466, ops=0.851),
    ],
}


def seed_v086_player_stats(db_path=None) -> dict[str, int | bool]:
    """신규/기존 DB에 세 선수의 시즌 기록을 한 번만 추가한다.

    같은 고유 키의 기존 기록은 절대 덮어쓰지 않는다. 시드 완료 표식이 생긴 뒤
    사용자가 데모 기록을 삭제해도 앱 실행 시 자동으로 다시 생성하지 않는다.
    """
    with connect(db_path) as conn:
        marker = conn.execute(
            "SELECT meta_value FROM app_metadata WHERE meta_key = ?", (V086_STATS_SEED_KEY,)
        ).fetchone()
        if marker:
            return {"already_seeded": True, "created_stats": 0, "updated_roster_status": 0}

        names = list(STAT_SEEDS)
        placeholders = ",".join("?" for _ in names)
        player_rows = conn.execute(
            f"SELECT player_id, name FROM players WHERE name IN ({placeholders})", names
        ).fetchall()
        player_ids = {str(row["name"]): int(row["player_id"]) for row in player_rows}

        # 초기 8명은 BATTERY의 관리 선수 데모 로스터이므로, 이전 버전에서
        # '관리 종료'로 표시됐던 문성우도 요청된 8명 분석 대상에 포함되도록 정리한다.
        roster_names = ["강시우", "윤태건", "서도현", "임재혁", "배준영", "조민석", "Marcus Lee", "문성우"]
        roster_placeholders = ",".join("?" for _ in roster_names)
        updated = conn.execute(
            f"UPDATE players SET agency_status = '관리 중' WHERE name IN ({roster_placeholders}) "
            "AND COALESCE(synthetic_code, '') LIKE 'SEED-DEMO-%'",
            roster_names,
        ).rowcount

    created = 0
    for player_name, records in STAT_SEEDS.items():
        player_id = player_ids.get(player_name)
        if player_id is None:
            continue
        for record in records:
            row = {
                **record,
                "player_id": player_id,
                "notes": "가상 시즌 기록 · v0.8.6 포트폴리오 데모 데이터 · 실제 공식 기록 아님",
                "data_source": "demo_seed_v086",
            }
            with connect(db_path) as conn:
                exists = conn.execute(
                    """SELECT 1 FROM player_season_stats
                       WHERE player_id=? AND season_year=? AND league=? AND team=? AND record_type=?""",
                    (player_id, row["season_year"], row["league"], row["team"], row["record_type"]),
                ).fetchone()
            if not exists:
                repo.add_season_stat(row, db_path)
                created += 1

    with connect(db_path) as conn:
        conn.execute(
            "INSERT OR IGNORE INTO app_metadata (meta_key, meta_value) VALUES (?, ?)",
            (V086_STATS_SEED_KEY, "completed"),
        )

    return {"already_seeded": False, "created_stats": created, "updated_roster_status": int(updated)}
