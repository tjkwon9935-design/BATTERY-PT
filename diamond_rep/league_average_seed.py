"""사전 조사한 KBO·NPB·MLB 연도별 리그 평균을 로컬 SQLite에 저장한다.

값은 리그 전체 정규시즌 집계 기준이며 포지션별 평균이 아니다.
모든 출처 URL과 집계 기준을 DB에 함께 보관한다.
"""
from __future__ import annotations

import json

from .db import connect

REVIEWED_AT = "2026-12-16"

# 2024~2026 정규시즌 리그 전체 평균.
# KBO: 야구나라의 리그 전체 팀 합산 기록.
# MLB: Baseball-Reference의 Major League Year-by-Year Batting/Pitching.
# NPB: 야구나라의 NPB 연도별 리그 평균 추이. 규정 표본(타자 100타수·투수 30이닝)을 기준으로 표시된 값.
ANNUAL_AVERAGES = [
    # KBO
    ("KBO", 2024, "타자", {"avg": 0.277, "obp": 0.352, "slg": 0.420, "ops": 0.772},
     "야구나라 · KBO 리그 시즌별 통계", "https://www.yagoonara.com/kbo-seasons",
     "정규시즌 KBO 전체 구단 합산 타자 평균", 10),
    ("KBO", 2024, "투수", {"era": 4.91, "whip": 1.50, "k_per_9": 7.62, "bb_per_9": 3.70},
     "야구나라 · KBO 리그 시즌별 통계", "https://www.yagoonara.com/kbo-seasons",
     "정규시즌 KBO 전체 구단 합산 투수 평균. K/9·BB/9는 공개 총계로 계산", 10),
    ("KBO", 2025, "타자", {"avg": 0.262, "obp": 0.338, "slg": 0.389, "ops": 0.727},
     "야구나라 · KBO 리그 시즌별 통계", "https://www.yagoonara.com/kbo-seasons",
     "정규시즌 KBO 전체 구단 합산 타자 평균", 10),
    ("KBO", 2025, "투수", {"era": 4.31, "whip": 1.40, "k_per_9": 7.77, "bb_per_9": 3.61},
     "야구나라 · KBO 리그 시즌별 통계", "https://www.yagoonara.com/kbo-seasons",
     "정규시즌 KBO 전체 구단 합산 투수 평균. K/9·BB/9는 공개 총계로 계산", 10),
    ("KBO", 2026, "타자", {"avg": 0.268, "obp": 0.346, "slg": 0.404, "ops": 0.751},
     "야구나라 · KBO 리그 시즌별 통계", "https://www.yagoonara.com/kbo-seasons",
     "정규시즌 KBO 전체 구단 합산 타자 평균", 10),
    ("KBO", 2026, "투수", {"era": 4.66, "whip": 1.46, "k_per_9": 7.80, "bb_per_9": 3.75},
     "야구나라 · KBO 리그 시즌별 통계", "https://www.yagoonara.com/kbo-seasons",
     "정규시즌 KBO 전체 구단 합산 투수 평균. K/9·BB/9는 공개 총계로 계산", 10),

    # MLB
    ("MLB", 2024, "타자", {"avg": 0.243, "obp": 0.312, "slg": 0.399, "ops": 0.711},
     "Baseball-Reference · Major League Batting Year-by-Year Averages",
     "https://www.baseball-reference.com/leagues/majors/bat.shtml",
     "정규시즌 MLB 전체 리그 타격 평균", 30),
    ("MLB", 2024, "투수", {"era": 4.07, "whip": 1.270, "k_per_9": 8.6, "bb_per_9": 3.1},
     "Baseball-Reference · Major League Pitching Year-by-Year Averages",
     "https://www.baseball-reference.com/leagues/majors/pitch.shtml",
     "정규시즌 MLB 전체 리그 투수 평균", 30),
    ("MLB", 2025, "타자", {"avg": 0.245, "obp": 0.315, "slg": 0.404, "ops": 0.719},
     "Baseball-Reference · Major League Batting Year-by-Year Averages",
     "https://www.baseball-reference.com/leagues/majors/bat.shtml",
     "정규시즌 MLB 전체 리그 타격 평균", 30),
    ("MLB", 2025, "투수", {"era": 4.15, "whip": 1.289, "k_per_9": 8.5, "bb_per_9": 3.2},
     "Baseball-Reference · Major League Pitching Year-by-Year Averages",
     "https://www.baseball-reference.com/leagues/majors/pitch.shtml",
     "정규시즌 MLB 전체 리그 투수 평균", 30),
    ("MLB", 2026, "타자", {"avg": 0.244, "obp": 0.318, "slg": 0.400, "ops": 0.719},
     "Baseball-Reference · Major League Batting Year-by-Year Averages",
     "https://www.baseball-reference.com/leagues/majors/bat.shtml",
     "정규시즌 MLB 전체 리그 타격 평균", 30),
    ("MLB", 2026, "투수", {"era": 4.17, "whip": 1.304, "k_per_9": 8.5, "bb_per_9": 3.4},
     "Baseball-Reference · Major League Pitching Year-by-Year Averages",
     "https://www.baseball-reference.com/leagues/majors/pitch.shtml",
     "정규시즌 MLB 전체 리그 투수 평균", 30),

    # NPB
    ("NPB", 2024, "타자", {"avg": 0.245, "obp": 0.305, "slg": 0.344, "ops": 0.649},
     "야구나라 · NPB 연도별 리그 평균 추이", "https://www.yagoonara.com/npb/wiki/league-stats",
     "규정 표본(타자 100타수 이상)을 대상으로 집계한 NPB 연도별 평균. 포지션별 평균 아님.", 12),
    ("NPB", 2024, "투수", {"era": 2.87, "whip": 1.18},
     "야구나라 · NPB 연도별 리그 평균 추이", "https://www.yagoonara.com/npb/wiki/league-stats",
     "규정 표본(투수 30이닝 이상)을 대상으로 집계한 NPB 연도별 평균. K/9·BB/9 공개값 없음.", 12),
    ("NPB", 2025, "타자", {"avg": 0.247, "obp": 0.309, "slg": 0.356, "ops": 0.665},
     "야구나라 · NPB 연도별 리그 평균 추이", "https://www.yagoonara.com/npb/wiki/league-stats",
     "규정 표본(타자 100타수 이상)을 대상으로 집계한 NPB 연도별 평균. 포지션별 평균 아님.", 12),
    ("NPB", 2025, "투수", {"era": 2.73, "whip": 1.18},
     "야구나라 · NPB 연도별 리그 평균 추이", "https://www.yagoonara.com/npb/wiki/league-stats",
     "규정 표본(투수 30이닝 이상)을 대상으로 집계한 NPB 연도별 평균. K/9·BB/9 공개값 없음.", 12),
    ("NPB", 2026, "타자", {"avg": 0.246, "obp": 0.309, "slg": 0.375, "ops": 0.685},
     "야구나라 · NPB 연도별 리그 평균 추이", "https://www.yagoonara.com/npb/wiki/league-stats",
     "2026 시즌 연말 집계의 규정 표본(타자 100타수 이상) 평균. 포지션별 평균 아님.", 12),
    ("NPB", 2026, "투수", {"era": 3.08},
     "야구나라 · NPB 연도별 리그 평균 추이", "https://www.yagoonara.com/npb/wiki/league-stats",
     "2026 시즌 연말 집계의 규정 표본(투수 30이닝 이상) 평균. 해당 페이지 WHIP 미제공.", 12),
]


def seed_annual_league_averages(db_path=None) -> int:
    """앱 시동 때 검증된 연도별 평균을 DB에 넣는다. 기존 사용자 기록은 변경하지 않는다."""
    with connect(db_path) as conn:
        for league, year, record_type, metrics, source_name, source_url, note, teams in ANNUAL_AVERAGES:
            conn.execute(
                """INSERT INTO league_annual_averages
                   (league, season_year, record_type, metrics_json, source_name, source_url,
                    source_note, team_count, reviewed_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                   ON CONFLICT(league, season_year, record_type) DO UPDATE SET
                     metrics_json=excluded.metrics_json,
                     source_name=excluded.source_name,
                     source_url=excluded.source_url,
                     source_note=excluded.source_note,
                     team_count=excluded.team_count,
                     reviewed_at=excluded.reviewed_at""",
                (league, year, record_type, json.dumps(metrics, ensure_ascii=False),
                 source_name, source_url, note, teams, REVIEWED_AT),
            )
    return len(ANNUAL_AVERAGES)
