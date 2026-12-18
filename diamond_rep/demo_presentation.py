"""발표 시연용 데모 DB 생성.

기존 기본 데모 시드(가상 선수 8명)를 새 파일에 만들고 시연 주인공 한도윤을 더한 뒤, 발표 동선에 맞게
날짜를 "생성일 기준 상대 날짜"로 다시 맞춘다. 언제 만들어도 대시보드
제안 3종(계약 만료 임박·협상 정체·미팅 후 무후속)과 업무 분류가
의도대로 뜨는 것이 목적이다.

안전 원칙:
- 기본 DB(data/diamond_rep.db)는 절대 덮어쓰지 않는다.
- 파일 이름에 'demo'가 들어간 별도 파일만 새로 만든다.
- 모든 기록은 가상 데모 데이터이며, 기존 DEMO 표시 방식을 유지한다.
"""
from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path

from .db import DEFAULT_DB_PATH, connect
from .startup import initialize_app_data

DEMO_DB_FILENAME = "battery_demo.db"


def _d(today: date, offset: int) -> str:
    return (today + timedelta(days=offset)).isoformat()


def _player_id(conn, name: str) -> int:
    row = conn.execute("SELECT player_id FROM players WHERE name = ?", (name,)).fetchone()
    if row is None:
        raise ValueError(f"데모 선수를 찾을 수 없습니다: {name}")
    return int(row[0])


def build_demo_database(db_path, today: date | None = None) -> dict:
    """시연용 DB를 새로 만들고 구성 요약을 반환한다.

    같은 이름의 시연 파일이 있으면 지우고 다시 만든다(초기화).
    기본 DB 경로이거나 이름에 'demo'가 없으면 거부한다.
    """
    today = today or date.today()
    path = Path(db_path).expanduser().resolve()
    if path == DEFAULT_DB_PATH.resolve():
        raise ValueError(
            "기본 DB(data/diamond_rep.db)는 시연용으로 덮어쓸 수 없습니다. "
            "battery_demo.db 같은 별도 파일을 지정하세요."
        )
    if "demo" not in path.name.lower():
        raise ValueError(
            "시연 DB 파일 이름에는 'demo'가 들어가야 합니다. "
            f"예: {DEMO_DB_FILENAME} (지정된 이름: {path.name})"
        )

    path.parent.mkdir(parents=True, exist_ok=True)
    for suffix in ("", "-wal", "-shm", "-journal"):
        candidate = Path(str(path) + suffix)
        if candidate.exists():
            candidate.unlink()

    initialize_app_data(path)
    _enrich_for_presentation(path, today)

    from .automation import attention_summary, detect_suggestions

    suggestions = detect_suggestions(today=today, db_path=path)
    attention = attention_summary(today=today, db_path=path)
    with connect(path) as conn:
        counts = {
            table: int(conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0])
            for table in (
                "players", "agents", "contracts", "negotiations",
                "negotiation_offers", "tasks", "activities",
                "sponsorship_deals", "player_season_stats",
                "contract_comparables",
            )
        }
        board = {
            "overdue_or_today": int(conn.execute(
                "SELECT COUNT(*) FROM tasks WHERE task_status <> '완료' "
                "AND due_date IS NOT NULL AND due_date <= ?",
                (today.isoformat(),)).fetchone()[0]),
            "this_week": int(conn.execute(
                "SELECT COUNT(*) FROM tasks WHERE task_status <> '완료' "
                "AND (due_date IS NULL OR due_date > ?)",
                (today.isoformat(),)).fetchone()[0]),
            "completed": int(conn.execute(
                "SELECT COUNT(*) FROM tasks WHERE task_status = '완료'"
            ).fetchone()[0]),
        }
    return {
        "db_path": str(path),
        "created_for_date": today.isoformat(),
        "counts": counts,
        "board": board,
        "attention": {
            "overdue": attention["overdue"],
            "due_today": attention["due_today"],
            "upcoming_3days": len(attention["upcoming_tasks"]),
        },
        "suggestions": [
            {"rule": s["rule"], "player_name": s["player_name"],
             "title": s["title"], "reason": s["reason"]}
            for s in suggestions
        ],
    }


def _enrich_for_presentation(path: Path, today: date) -> None:
    with connect(path) as conn:
        pid = {name: _player_id(conn, name) for name in (
            "강시우", "윤태건", "서도현", "임재혁",
            "배준영", "조민석", "Marcus Lee", "문성우",
        )}

        # --- 계약: 주인공 한도윤만 만료 임박으로 두고, 강시우 계약은 넉넉히 미룬다.
        conn.execute(
            "UPDATE contracts SET start_date = ?, end_date = ? "
            "WHERE player_id = ? AND contract_type = '선수-구단 계약'",
            (_d(today, -400), _d(today, 430), pid["강시우"]))
        conn.execute(
            "UPDATE contracts SET start_date = ?, end_date = ? "
            "WHERE player_id = ? AND contract_type = '에이전시 위임 계약'",
            (_d(today, -400), _d(today, 330), pid["강시우"]))
        # 윤태건 위임 계약은 넉넉하게 미뤄 계약 만료 제안이 중복되지 않게 한다.
        conn.execute(
            "UPDATE contracts SET start_date = ?, end_date = ? "
            "WHERE player_id = ? AND contract_type = '에이전시 위임 계약'",
            (_d(today, -300), _d(today, 400), pid["윤태건"]))
        conn.execute(
            "UPDATE contracts SET start_date = ?, end_date = ? "
            "WHERE player_id = ? AND contract_type = '선수-구단 계약'",
            (_d(today, -200), _d(today, 520), pid["서도현"]))
        conn.execute(
            "UPDATE contracts SET start_date = ?, end_date = ? "
            "WHERE player_id = ? AND contract_type = '에이전시 위임 계약'",
            (_d(today, -10), _d(today, 355), pid["임재혁"]))

        # --- 협상: 진행 중(강시우)·보류 정체(윤태건)·성사(임재혁)·결렬(배준영)
        negotiation_plan = {
            # 선수: (시작 오프셋, [(제안 오프셋, 제안 주체), ...])
            "강시우": (-32, [(-27, "구단"), (-18, "에이전시")]),
            "윤태건": (-50, [(-45, "구단"), (-28, "에이전시")]),
            "임재혁": (-40, [(-35, "구단"), (-28, "에이전시")]),
            "배준영": (-29, [(-25, "구단"), (-19, "에이전시")]),
        }
        for name, (start_offset, offers) in negotiation_plan.items():
            row = conn.execute(
                "SELECT negotiation_id FROM negotiations WHERE player_id = ? "
                "ORDER BY negotiation_id LIMIT 1", (pid[name],)).fetchone()
            if row is None:
                continue
            negotiation_id = int(row[0])
            conn.execute(
                "UPDATE negotiations SET start_date = ?, target_season = ? "
                "WHERE negotiation_id = ?",
                (_d(today, start_offset), today.year + 1, negotiation_id))
            for offset, proposer in offers:
                conn.execute(
                    "UPDATE negotiation_offers SET proposal_date = ? "
                    "WHERE negotiation_id = ? AND proposer = ?",
                    (_d(today, offset), negotiation_id, proposer))
            # 이벤트 날짜가 제안보다 최근이면 정체 판정이 깨지므로 함께 맞춘다.
            conn.execute(
                "UPDATE negotiation_events SET event_date = ? "
                "WHERE negotiation_id = ?",
                (_d(today, offers[-1][0]), negotiation_id))

        # --- 업무: 기한 지남 2 · 오늘 마감 1 · 3일 이내 3 · 이후 3 · 완료 3
        task_plan = [
            # (기존 제목 일부, 마감 오프셋, 상태, 우선순위)
            ("재계약 조건 초안 작성", 5, "대기", "보통"),
            ("갱신 계약서 발송", -2, "대기", "높음"),
            ("2차 협상 일정 조율", 0, "진행 중", "높음"),
            ("가족 면담 일정 확인", 10, "대기", "보통"),
            ("다음 시즌 계약 검토 자료 정리", 2, "대기", "보통"),
            ("구단 제안 조건 요약 전달", 1, "진행 중", "보통"),
            ("최근 시즌 기록 검토", 3, "대기", "보통"),
            ("2차 협의 안건 작성", -7, "완료", "보통"),
        ]
        for title, offset, status, priority in task_plan:
            conn.execute(
                "UPDATE tasks SET due_date = ?, task_status = ?, priority = ?, "
                "completed_at = ? WHERE title = ?",
                (_d(today, offset), status, priority,
                 _d(today, offset + 1) if status == "완료" else None, title))
        extra_tasks = [
            (pid["서도현"], "스폰서 촬영 일정 확정", -1, "대기", "보통", "오세준",
             "DEMO · 시연용 가상 업무입니다."),
            (pid["조민석"], "진로 상담 자료 준비", 6, "대기", "보통", "오세준",
             "DEMO · 시연용 가상 업무입니다."),
            (pid["강시우"], "구단 미팅 자료 준비", -3, "완료", "보통", "한지민",
             "DEMO · 시연용 가상 업무입니다."),
            (pid["윤태건"], "계약서 초안 검토", -4, "완료", "보통", "한지민",
             "DEMO · 시연용 가상 업무입니다."),
        ]
        for player_id, title, offset, status, priority, agent, desc in extra_tasks:
            conn.execute(
                "INSERT INTO tasks (player_id, title, description, due_date, "
                "priority, task_status, assigned_agent, completed_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (player_id, title, desc, _d(today, offset), priority, status,
                 agent, _d(today, offset + 1) if status == "완료" else None))

        # --- 활동: 서도현 선수 면담(-4일, 후속 없음)이 후속 연락 제안을 만든다.
        conn.execute(
            "UPDATE activities SET activity_date = ? WHERE player_id = ? "
            "AND activity_type = '기타'", (_d(today, -9), pid["조민석"]))
        conn.execute(
            "INSERT INTO activities (player_id, activity_type, activity_date, "
            "description, assigned_agent, next_action, next_action_date) "
            "VALUES (?, '선수 면담', ?, ?, '오세준', NULL, NULL)",
            (pid["서도현"], _d(today, -4),
             "DEMO · 시연용 가상 면담 기록입니다. 후속 연락이 아직 없습니다."))
        conn.execute(
            "INSERT INTO activities (player_id, activity_type, activity_date, "
            "description, assigned_agent, next_action, next_action_date) "
            "VALUES (?, '전화/이메일', ?, ?, '한지민', ?, ?)",
            (pid["강시우"], _d(today, -1),
             "DEMO · 시연용 가상 연락 기록입니다. 재계약 검토 일정 확인.",
             "재계약 조건 초안 작성", _d(today, 5)))

        # --- 스폰서십: 체결·협상중·제안 사례를 골고루
        conn.execute(
            "UPDATE sponsorship_deals SET start_date = ?, end_date = ? "
            "WHERE player_id = ?", (_d(today, -30), _d(today, 335), pid["강시우"]))
        conn.execute(
            "UPDATE sponsorship_deals SET start_date = ?, end_date = ? "
            "WHERE player_id = ?", (_d(today, 15), _d(today, 120), pid["윤태건"]))
        sponsor = conn.execute(
            "SELECT sponsor_id FROM sponsors ORDER BY sponsor_id LIMIT 1").fetchone()
        if sponsor is not None:
            conn.execute(
                "INSERT INTO sponsorship_deals (player_id, sponsor_id, deal_title, "
                "deal_type, start_date, end_date, deal_status, deal_amount, "
                "currency, deliverables, notes) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (pid["임재혁"], int(sponsor[0]), "시즌 장비 협업 제안 (가상)",
                 "용품 후원", _d(today, 20), _d(today, 200), "제안",
                 8_000_000, "KRW", "시즌 촬영 1회",
                 "DEMO · 시연용 가상 스폰서십 데이터입니다."))

        # --- 성적: 2026시즌 비교 집단(타자 5명·투수 2명)을 채운다.
        # 조민석·Marcus Lee는 시연 설정상 KBO 가상 기록으로 맞춘다.
        conn.execute(
            "UPDATE players SET league = 'KBO', current_team = '수원 위즈덤 (가상)', "
            "notes = 'DEMO · 시연 설정: 대학 졸업 후 KBO 가상 데뷔 시즌' "
            "WHERE player_id = ?", (pid["조민석"],))
        conn.execute(
            "UPDATE players SET league = 'KBO', current_team = '서울 블루웨일즈', "
            "notes = 'DEMO · 시연 설정: KBO 외국인 선수 가상 프로필' "
            "WHERE player_id = ?", (pid["Marcus Lee"],))
        season = 2026
        extra_stats = [
            dict(player_id=pid["임재혁"], season_year=season, league="KBO",
                 team="인천 스카이호크스", record_type="타자", games=126,
                 plate_appearances=520, at_bats=452, hits=132, home_runs=22,
                 rbi=78, walks=52, strikeouts=96, stolen_bases=9,
                 avg=0.292, obp=0.371, slg=0.499, ops=0.870),
            dict(player_id=pid["조민석"], season_year=season, league="KBO",
                 team="수원 위즈덤 (가상)", record_type="타자", games=98,
                 plate_appearances=360, at_bats=322, hits=86, home_runs=15,
                 rbi=54, walks=28, strikeouts=88, stolen_bases=1,
                 avg=0.267, obp=0.331, slg=0.459, ops=0.790),
            dict(player_id=pid["Marcus Lee"], season_year=season, league="KBO",
                 team="서울 블루웨일즈", record_type="타자", games=121,
                 plate_appearances=505, at_bats=448, hits=127, home_runs=24,
                 rbi=82, walks=44, strikeouts=112, stolen_bases=4,
                 avg=0.283, obp=0.355, slg=0.485, ops=0.840),
            dict(player_id=pid["배준영"], season_year=season, league="KBO",
                 team="광주 타이드", record_type="투수", games=44,
                 games_started=3, innings_pitched="72.1", wins=5, losses=3,
                 saves=3, holds=14, pitch_strikeouts=81, pitch_walks=31,
                 era=3.85, whip=1.32),
        ]
        for stat in extra_stats:
            columns = ", ".join(stat) + ", notes, data_source"
            placeholders = ", ".join("?" for _ in stat) + ", ?, ?"
            conn.execute(
                f"INSERT OR IGNORE INTO player_season_stats ({columns}) "
                f"VALUES ({placeholders})",
                (*stat.values(),
                 "DEMO · 시연용 가상 시즌 기록입니다. 실제 성적이 아닙니다.",
                 "demo_seed_v052"))


        # --- 시연 주인공: 기존 8명에 없는 새 가상 선수 한도윤 (시연 DB에만 존재)
        cur = conn.execute(
            "INSERT INTO players (name, birth_date, nationality, position, bats, "
            "throws, height_cm, weight_kg, current_team, league, agency_status, "
            "career, assigned_agent, notes, portrait_key, is_synthetic, synthetic_code) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?)",
            ("한도윤", "1999-06-18", "대한민국", "우익수", "좌타", "우투",
             184, 86, "대전 코메츠 (가상)", "KBO", "관리 중",
             "가상 데이터: 발표 시연 주인공으로 새로 만든 우익수 프로필 예시",
             "오세준",
             "DEMO · 발표 시연용으로 생성한 가상 선수입니다. 실제 선수와 무관합니다.",
             "portrait_09", "SEED-DEMO-PRESENT-000001"))
        hero = int(cur.lastrowid)
        conn.executemany(
            "INSERT INTO contracts (player_id, contract_type, counterparty, "
            "start_date, end_date, contract_status, contract_amount, currency, notes) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [
                (hero, "에이전시 위임 계약", "BATTERY", _d(today, -365),
                 _d(today, 365), "체결", None, None,
                 "DEMO · 시연용 가상 위임 계약입니다."),
                (hero, "선수-구단 계약", "대전 코메츠 (가상)", _d(today, -320),
                 _d(today, 45), "체결", 320_000_000, "KRW",
                 "DEMO · 시연용 가상 계약입니다. 실제 계약이 아닙니다."),
            ])
        cur = conn.execute(
            "INSERT INTO negotiations (player_id, club_name, league, currency, "
            "status, start_date, target_season, assigned_agent, target_amount, "
            "minimum_amount, notes) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (hero, "대전 코메츠 (가상)", "KBO", "KRW", "진행 중",
             _d(today, -30), today.year + 1, "오세준", 440_000_000,
             400_000_000,
             "DEMO · 포트폴리오 시연용 가상 협상 데이터입니다. 실제 구단 협상이 아닙니다."))
        hero_negotiation = int(cur.lastrowid)
        conn.executemany(
            "INSERT INTO negotiation_offers (negotiation_id, sequence_no, "
            "proposal_date, proposer, annual_amount, contract_years, "
            "guaranteed_amount, signing_bonus, conditions, notes) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [
                (hero_negotiation, 1, _d(today, -24), "구단", 360_000_000, 2,
                 600_000_000, 100_000_000,
                 "최근 세 시즌 성적 상승을 반영한 구단 제안 (가상).",
                 "DEMO · 시연용 가상 제안 기록입니다."),
                (hero_negotiation, 2, _d(today, -12), "에이전시", 440_000_000, 2,
                 760_000_000, 150_000_000,
                 "OPS 0.912와 우익수 수비 기여를 근거로 재검토 요청 (가상).",
                 "DEMO · 시연용 가상 제안 기록입니다."),
            ])
        conn.execute(
            "INSERT INTO negotiation_events (negotiation_id, event_date, "
            "event_type, description) VALUES (?, ?, ?, ?)",
            (hero_negotiation, _d(today, -12), "에이전시 역제안",
             "DEMO · 시연용 가상 협상 기록입니다."))
        hero_stats = [
            dict(season_year=2024, games=118, plate_appearances=470, at_bats=418,
                 hits=116, home_runs=14, rbi=58, walks=38, strikeouts=92,
                 stolen_bases=7, avg=0.278, obp=0.340, slg=0.458, ops=0.798),
            dict(season_year=2025, games=129, plate_appearances=528, at_bats=464,
                 hits=134, home_runs=21, rbi=74, walks=47, strikeouts=88,
                 stolen_bases=9, avg=0.289, obp=0.362, slg=0.493, ops=0.855),
            dict(season_year=2026, games=134, plate_appearances=558, at_bats=488,
                 hits=150, home_runs=27, rbi=91, walks=54, strikeouts=84,
                 stolen_bases=11, avg=0.307, obp=0.381, slg=0.531, ops=0.912),
        ]
        for stat in hero_stats:
            conn.execute(
                "INSERT INTO player_season_stats (player_id, season_year, league, "
                "team, record_type, games, plate_appearances, at_bats, hits, "
                "home_runs, rbi, walks, strikeouts, stolen_bases, avg, obp, slg, "
                "ops, notes, data_source) VALUES (?, ?, 'KBO', ?, '타자', ?, ?, ?, "
                "?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'demo_seed_v052')",
                (hero, stat["season_year"], "대전 코메츠 (가상)", stat["games"],
                 stat["plate_appearances"], stat["at_bats"], stat["hits"],
                 stat["home_runs"], stat["rbi"], stat["walks"],
                 stat["strikeouts"], stat["stolen_bases"], stat["avg"],
                 stat["obp"], stat["slg"], stat["ops"],
                 "DEMO · 시연용 가상 시즌 기록입니다. 실제 성적이 아닙니다."))
        conn.executemany(
            "INSERT INTO tasks (player_id, title, description, due_date, priority, "
            "task_status, assigned_agent, completed_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            [
                (hero, "한도윤 재계약 조건 비교표 정리",
                 "DEMO · 시연용 가상 업무입니다.", _d(today, 2), "높음",
                 "진행 중", "오세준", None),
                (hero, "구단 2차 미팅 자료 준비",
                 "DEMO · 시연용 가상 업무입니다.", _d(today, -5), "보통",
                 "완료", "오세준", _d(today, -4)),
            ])
        conn.executemany(
            "INSERT INTO activities (player_id, activity_type, activity_date, "
            "description, assigned_agent, next_action, next_action_date) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            [
                (hero, "선수 면담", _d(today, -8),
                 "DEMO · 시연용 가상 면담 기록입니다. 재계약 희망 조건 확인.",
                 "오세준", "한도윤 재계약 조건 비교표 정리", _d(today, 2)),
                (hero, "구단 미팅", _d(today, -12),
                 "DEMO · 시연용 가상 미팅 기록입니다. 에이전시 역제안 전달.",
                 "오세준", "구단 회신 확인", _d(today, 4)),
            ])
        sponsor = conn.execute(
            "SELECT sponsor_id FROM sponsors ORDER BY sponsor_id LIMIT 1").fetchone()
        if sponsor is not None:
            conn.execute(
                "INSERT INTO sponsorship_deals (player_id, sponsor_id, deal_title, "
                "deal_type, start_date, end_date, deal_status, deal_amount, "
                "currency, deliverables, notes) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (hero, int(sponsor[0]), "시즌 응원 콘텐츠 협업 (가상)",
                 "콘텐츠 제작", _d(today, -20), _d(today, 160), "체결",
                 18_000_000, "KRW", "시즌 콘텐츠 촬영 2회",
                 "DEMO · 시연용 가상 스폰서십 데이터입니다."))

        conn.execute(
            "INSERT OR REPLACE INTO app_metadata (meta_key, meta_value) VALUES (?, ?)",
            ("demo_presentation_created_for", today.isoformat()))
