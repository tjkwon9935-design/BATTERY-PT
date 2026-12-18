"""초기 8명 CRM 데모 선수와 기본 업무 자료를 준비한다."""
from __future__ import annotations

from datetime import date, timedelta

from . import repository as repo
from .db import connect


def _d(offset: int) -> str:
    return (date.today() + timedelta(days=offset)).isoformat()


def seed_if_empty(db_path=None) -> bool:
    with connect(db_path) as conn:
        operational_count = conn.execute("SELECT COUNT(*) FROM players").fetchone()[0]
        if operational_count > 0:
            return False

    # 가상 에이전트 디렉터리. 실제 자격이나 소속을 의미하지 않는다.
    for agent in [
        dict(name="한지민", email="jimin@example.test", phone="010-0000-0001",
             specialties="KBO 선수 관리", certification_status="미등록", agent_status="활동"),
        dict(name="오세준", email="sejun@example.test", phone="010-0000-0002",
             specialties="선수 관리 및 계약 지원", certification_status="미등록", agent_status="활동"),
    ]:
        repo.add_agent(agent, db_path)

    base = dict(nationality="대한민국", league="KBO")
    players = [
        dict(name="강시우", portrait_key="portrait_01", birth_date="1998-03-12", position="투수", bats="우타", throws="우투",
             height_cm=190, weight_kg=92, current_team="서울 블루웨일즈", agency_status="관리 중", assigned_agent="한지민",
             career="가상 데이터: 선발 투수 프로필 예시", **base),
        dict(name="윤태건", portrait_key="portrait_02", birth_date="1996-07-21", position="포수", bats="우타", throws="우투",
             height_cm=183, weight_kg=88, current_team="부산 마린스", agency_status="관리 중", assigned_agent="한지민",
             career="가상 데이터: 포수 프로필 예시", **base),
        dict(name="서도현", portrait_key="portrait_03", birth_date="1999-11-02", position="유격수", bats="좌타", throws="우투",
             height_cm=178, weight_kg=76, current_team="대구 썬더스", agency_status="관리 중", assigned_agent="오세준",
             career="가상 데이터: 내야수 프로필 예시", **base),
        dict(name="임재혁", portrait_key="portrait_04", birth_date="2001-05-30", position="중견수", bats="좌타", throws="좌투",
             height_cm=181, weight_kg=79, current_team="인천 스카이호크스", agency_status="관리 중", assigned_agent="오세준",
             notes="가상 데이터: 출루 능력이 좋은 좌타 외야수 프로필 예시.", **base),
        dict(name="배준영", portrait_key="portrait_05", birth_date="2002-01-15", position="투수", bats="좌타", throws="좌투",
             current_team="광주 타이드", agency_status="관리 중", assigned_agent="한지민",
             notes="가상 데이터: 좌완 투수 프로필 예시.", **base),
        dict(name="조민석", portrait_key="portrait_06", birth_date="2003", position="1루수", bats="우타", throws="우투",
             current_team="○○대학교", league="아마추어", agency_status="관리 중",
             assigned_agent="오세준", nationality="대한민국",
             notes="가상 데이터: 장타 능력을 갖춘 선수의 기본 프로필 예시."),
        dict(name="Marcus Lee", portrait_key="portrait_07", birth_date="1997-09-09", position="3루수", bats="우타", throws="우투",
             current_team="퍼시픽 오션스 (가상)", league="마이너리그", agency_status="관리 중",
             nationality="미국", assigned_agent="한지민"),
        dict(name="문성우", portrait_key="portrait_08", birth_date="2000-04-04", position="2루수", bats="양타", throws="우투",
             current_team="독립 야구단 (가상)", league="독립리그", agency_status="관리 종료",
             assigned_agent="오세준", nationality="대한민국",
             notes="가상 데이터: 현재 에이전시 관리가 종료된 선수"),
    ]
    ids = [
        repo.add_player({**player, "is_synthetic": 1, "synthetic_code": f"SEED-DEMO-{index:06d}"}, db_path)
        for index, player in enumerate(players, start=1)
    ]

    contracts = [
        (0, "에이전시 위임 계약", "BATTERY", -400, 330, "체결", None, None),
        (0, "선수-구단 계약", "서울 블루웨일즈", -400, 45, "체결", 300_000_000, "KRW"),
        (1, "에이전시 위임 계약", "BATTERY", -700, 20, "체결", None, None),
        (2, "선수-구단 계약", "대구 썬더스", -200, 520, "체결", 180_000_000, "KRW"),
        (3, "에이전시 위임 계약", "BATTERY", 0, 365, "협상중", None, None),
        (1, "선수-구단 계약", "부산 마린스", -1200, -30, "만료", 250_000_000, "KRW"),
    ]
    for i, ctype, party, s, e, status, amount, cur in contracts:
        repo.add_contract(dict(player_id=ids[i], contract_type=ctype, counterparty=party,
                               start_date=_d(s), end_date=_d(e), contract_status=status,
                               contract_amount=amount, currency=cur), db_path)

    activities = [
        (0, "구단 미팅", -10, "가상 데이터: 시즌 후 선수 관리 방향 논의", "한지민", "재계약 조건 초안 작성", 5),
        (1, "전화/이메일", -6, "가상 데이터: 위임 계약 갱신 의사 확인", "한지민", "갱신 계약서 발송", 3),
        (3, "계약 협상", -3, "가상 데이터: 위임 계약 조건 1차 협의", "오세준", "2차 협상 일정 조율", 7),
        (4, "선수 면담", -2, "가상 데이터: 에이전시 소개 및 향후 계획 공유", "한지민", "가족 면담 일정 확인", 10),
        (5, "기타", -1, "가상 데이터: 선수 기본 이력 및 향후 계획 확인", "오세준", None, None),
    ]
    for i, atype, off, desc, agent, nxt, nxt_off in activities:
        repo.add_activity(dict(player_id=ids[i], activity_type=atype, activity_date=_d(off),
                               description=desc, assigned_agent=agent, next_action=nxt,
                               next_action_date=_d(nxt_off) if nxt_off is not None else None), db_path)

    # 야구 시즌 기록은 초기 포트폴리오 데모 예시로 제공한다.
    repo.add_season_stat(dict(
        player_id=ids[0], season_year=2025, league="KBO", team="서울 블루웨일즈",
        record_type="투수", games=27, games_started=27, innings_pitched="158.2",
        wins=10, losses=7, saves=0, holds=0, pitch_strikeouts=136, pitch_walks=39,
        era=3.62, whip=1.24, notes="가상 시즌 기록 · 포트폴리오 데모 데이터", data_source="demo_seed_v052",
    ), db_path)
    repo.add_season_stat(dict(
        player_id=ids[1], season_year=2025, league="KBO", team="부산 마린스",
        record_type="타자", games=118, plate_appearances=455, at_bats=402, hits=116,
        home_runs=14, rbi=63, walks=41, strikeouts=72, stolen_bases=2,
        avg=0.289, obp=0.361, slg=0.448, ops=0.809,
        notes="가상 시즌 기록 · 포트폴리오 데모 데이터", data_source="demo_seed_v052",
    ), db_path)
    repo.add_season_stat(dict(
        player_id=ids[2], season_year=2025, league="KBO", team="대구 썬더스",
        record_type="타자", games=132, plate_appearances=552, at_bats=493, hits=145,
        home_runs=9, rbi=58, walks=46, strikeouts=81, stolen_bases=18,
        avg=0.294, obp=0.365, slg=0.411, ops=0.776,
        notes="가상 시즌 기록 · 포트폴리오 데모 데이터", data_source="demo_seed_v052",
    ), db_path)
    # 선수 성적 분석 화면에서 시즌별 추이를 확인할 수 있도록 가상 다년 기록을 추가한다.
    # 아래 기록은 실제 선수 및 실제 구단의 성적이 아니다.
    demo_stats = [
        # 강시우: 투수 / KBO
        dict(player_id=ids[0], season_year=2024, league="KBO", team="서울 블루웨일즈",
             record_type="투수", games=25, games_started=25, innings_pitched="142.1",
             wins=8, losses=8, pitch_strikeouts=118, pitch_walks=42, era=3.98, whip=1.31,
             notes="가상 시즌 기록 · 포트폴리오 데모 데이터"),
        dict(player_id=ids[0], season_year=2026, league="KBO", team="서울 블루웨일즈",
             record_type="투수", games=29, games_started=29, innings_pitched="165.0",
             wins=13, losses=6, pitch_strikeouts=151, pitch_walks=35, era=3.44, whip=1.18,
             notes="가상 시즌 기록 · 포트폴리오 데모 데이터"),
        # 윤태건: 타자 / KBO
        dict(player_id=ids[1], season_year=2024, league="KBO", team="부산 마린스",
             record_type="타자", games=105, plate_appearances=390, at_bats=345, hits=96,
             home_runs=11, rbi=49, walks=34, strikeouts=68, stolen_bases=1,
             avg=0.278, obp=0.349, slg=0.420, ops=0.769,
             notes="가상 시즌 기록 · 포트폴리오 데모 데이터"),
        dict(player_id=ids[1], season_year=2026, league="KBO", team="부산 마린스",
             record_type="타자", games=125, plate_appearances=490, at_bats=431, hits=130,
             home_runs=19, rbi=76, walks=45, strikeouts=74, stolen_bases=3,
             avg=0.302, obp=0.375, slg=0.482, ops=0.857,
             notes="가상 시즌 기록 · 포트폴리오 데모 데이터"),
        # 서도현: 타자 / KBO
        dict(player_id=ids[2], season_year=2024, league="KBO", team="대구 썬더스",
             record_type="타자", games=120, plate_appearances=480, at_bats=431, hits=121,
             home_runs=6, rbi=48, walks=38, strikeouts=77, stolen_bases=14,
             avg=0.281, obp=0.351, slg=0.395, ops=0.746,
             notes="가상 시즌 기록 · 포트폴리오 데모 데이터"),
        dict(player_id=ids[2], season_year=2026, league="KBO", team="대구 썬더스",
             record_type="타자", games=134, plate_appearances=565, at_bats=501, hits=151,
             home_runs=12, rbi=65, walks=49, strikeouts=79, stolen_bases=22,
             avg=0.301, obp=0.378, slg=0.438, ops=0.816,
             notes="가상 시즌 기록 · 포트폴리오 데모 데이터"),
        # 임재혁: 타자 / 기본 CRM 예시
        dict(player_id=ids[3], season_year=2025, league="KBO", team="인천 스카이호크스",
             record_type="타자", games=108, plate_appearances=420, at_bats=365, hits=102,
             home_runs=18, rbi=61, walks=43, strikeouts=91, stolen_bases=7,
             avg=0.279, obp=0.365, slg=0.482, ops=0.847,
             notes="가상 시즌 기록 · 포트폴리오 데모 데이터"),
        # 배준영: 투수 / 기본 CRM 예시
        dict(player_id=ids[4], season_year=2025, league="KBO", team="광주 타이드",
             record_type="투수", games=38, games_started=2, innings_pitched="68.2",
             wins=4, losses=3, saves=2, holds=11, pitch_strikeouts=72, pitch_walks=29,
             era=3.41, whip=1.27, notes="가상 시즌 기록 · 포트폴리오 데모 데이터"),
    ]
    for stat in demo_stats:
        repo.add_season_stat({**stat, "data_source": "demo_seed_v052"}, db_path)

    # 가상 스폰서와 협업 계약 샘플
    sponsor_ids = [
        repo.add_sponsor(dict(company_name="그랜드 스포츠웨어", industry="스포츠 의류", contact_name="김민정",
                              email="partner1@example.test", notes="가상 기업 데이터"), db_path),
        repo.add_sponsor(dict(company_name="필드웨이브", industry="스포츠 음료", contact_name="이도윤",
                              email="partner2@example.test", notes="가상 기업 데이터"), db_path),
    ]
    repo.add_sponsorship_deal(dict(
        player_id=ids[0], sponsor_id=sponsor_ids[0], deal_title="시즌 공식 의류 협업",
        deal_type="용품 후원", start_date=_d(-30), end_date=_d(335), deal_status="체결",
        deal_amount=12_000_000, currency="KRW", deliverables="시즌 촬영 1회, 공식 행사 1회",
        notes="가상 데모 계약 데이터",
    ), db_path)
    repo.add_sponsorship_deal(dict(
        player_id=ids[1], sponsor_id=sponsor_ids[1], deal_title="브랜드 콘텐츠 협업 제안",
        deal_type="콘텐츠 제작", start_date=_d(15), end_date=_d(120), deal_status="협상중",
        deal_amount=5_000_000, currency="KRW", deliverables="SNS 콘텐츠 2건",
        notes="가상 데모 계약 데이터",
    ), db_path)


    # 초기 데모 선수의 시즌 기록도 별도의 가상 샘플 출처로 표시한다.
    with connect(db_path) as conn:
        for player_id in ids:
            player = conn.execute(
                "SELECT synthetic_code FROM players WHERE player_id = ?", (player_id,)
            ).fetchone()
            if player:
                conn.execute(
                    "UPDATE player_season_stats SET data_source='demo_seed_v052' "
                    "WHERE player_id=? AND data_source='manual'",
                    (player_id,),
                )
    return True


# ---------------------------------------------------------------------------
# v0.8.1.1: 안전한 초기 데모 선수 복구
# 기존 CRM 데이터는 수정/삭제하지 않고 SEED-DEMO 선수 중 누락된 항목만 복구한다.
DEMO_PLAYER_NAMES = (
    "강시우", "윤태건", "서도현", "임재혁", "배준영", "조민석", "Marcus Lee", "문성우",
)


def count_original_demo_players(db_path=None) -> int:
    """초기 데모 선수 8명 중 현재 DB에 존재하는 선수 수를 반환한다."""
    placeholders = ",".join("?" for _ in DEMO_PLAYER_NAMES)
    with connect(db_path) as conn:
        row = conn.execute(
            f"""SELECT COUNT(DISTINCT player_id) AS n FROM players
                WHERE synthetic_code LIKE 'SEED-DEMO-%' OR name IN ({placeholders})""",
            DEMO_PLAYER_NAMES,
        ).fetchone()
    return int(row["n"] or 0)


def restore_original_demo_players(db_path=None) -> dict[str, int]:
    """초기 데모 선수 8명과 기본 시연 기록을 누락된 부분만 복구한다.

    - 같은 synthetic_code 또는 선수 이름이 있으면 기존 player_id와 데이터를 보존한다.
    - 기존 계약/활동/시즌 기록은 덮어쓰지 않는다.
    - 반복 실행해도 선수, 계약, 활동, 시즌 기록이 중복 생성되지 않도록 한다.
    - 대규모 분석용 가상 선수는 생성하지 않는다.
    """
    base = dict(nationality="대한민국", league="KBO")
    players = [
        dict(name="강시우", portrait_key="portrait_01", birth_date="1998-03-12", position="투수", bats="우타", throws="우투",
             height_cm=190, weight_kg=92, current_team="서울 블루웨일즈", agency_status="관리 중", assigned_agent="한지민",
             career="가상 데이터: 선발 투수 프로필 예시", **base),
        dict(name="윤태건", portrait_key="portrait_02", birth_date="1996-07-21", position="포수", bats="우타", throws="우투",
             height_cm=183, weight_kg=88, current_team="부산 마린스", agency_status="관리 중", assigned_agent="한지민",
             career="가상 데이터: 포수 프로필 예시", **base),
        dict(name="서도현", portrait_key="portrait_03", birth_date="1999-11-02", position="유격수", bats="좌타", throws="우투",
             height_cm=178, weight_kg=76, current_team="대구 썬더스", agency_status="관리 중", assigned_agent="오세준",
             career="가상 데이터: 내야수 프로필 예시", **base),
        dict(name="임재혁", portrait_key="portrait_04", birth_date="2001-05-30", position="중견수", bats="좌타", throws="좌투",
             height_cm=181, weight_kg=79, current_team="인천 스카이호크스", agency_status="관리 중", assigned_agent="오세준",
             notes="가상 데이터: 출루 능력이 좋은 좌타 외야수 프로필 예시.", **base),
        dict(name="배준영", portrait_key="portrait_05", birth_date="2002-01-15", position="투수", bats="좌타", throws="좌투",
             current_team="광주 타이드", agency_status="관리 중", assigned_agent="한지민",
             notes="가상 데이터: 좌완 투수 프로필 예시.", **base),
        dict(name="조민석", portrait_key="portrait_06", birth_date="2003", position="1루수", bats="우타", throws="우투",
             current_team="○○대학교", league="아마추어", agency_status="관리 중", assigned_agent="오세준",
             nationality="대한민국", notes="가상 데이터: 장타 능력을 갖춘 선수의 기본 프로필 예시."),
        dict(name="Marcus Lee", portrait_key="portrait_07", birth_date="1997-09-09", position="3루수", bats="우타", throws="우투",
             current_team="퍼시픽 오션스 (가상)", league="마이너리그", agency_status="관리 중",
             nationality="미국", assigned_agent="한지민"),
        dict(name="문성우", portrait_key="portrait_08", birth_date="2000-04-04", position="2루수", bats="양타", throws="우투",
             current_team="독립 야구단 (가상)", league="독립리그", agency_status="관리 종료",
             nationality="대한민국", assigned_agent="오세준", notes="가상 데이터: 현재 에이전시 관리가 종료된 선수"),
    ]

    counts = {"created_players": 0, "existing_players": 0, "created_stats": 0,
              "created_contracts": 0, "created_activities": 0,
              "created_sponsorship_deals": 0}

    # 담당자 이름이 프로필에 연결되어 있으므로 없는 샘플 담당자만 추가한다.
    agent_seeds = [
        dict(name="한지민", email="jimin@example.test", phone="010-0000-0001",
             specialties="KBO 선수 관리", certification_status="미등록", agent_status="활동"),
        dict(name="오세준", email="sejun@example.test", phone="010-0000-0002",
             specialties="선수 관리 및 계약 지원", certification_status="미등록", agent_status="활동"),
    ]
    for agent in agent_seeds:
        with connect(db_path) as conn:
            exists = conn.execute("SELECT 1 FROM agents WHERE name = ? COLLATE NOCASE", (agent["name"],)).fetchone()
        if not exists:
            repo.add_agent(agent, db_path)

    player_ids: list[int] = []
    for index, player in enumerate(players, start=1):
        code = f"SEED-DEMO-{index:06d}"
        with connect(db_path) as conn:
            existing = conn.execute(
                "SELECT player_id FROM players WHERE synthetic_code = ? OR name = ? ORDER BY player_id LIMIT 1",
                (code, player["name"]),
            ).fetchone()
        if existing:
            player_id = int(existing["player_id"])
            counts["existing_players"] += 1
        else:
            player_id = repo.add_player(
                {**player, "is_synthetic": 1, "synthetic_code": code}, db_path
            )
            counts["created_players"] += 1
        player_ids.append(player_id)

    # 데모 시즌 기록: 기존 시즌 기록은 그대로 두고 없는 고유 행만 추가한다.
    stat_seeds = [
        dict(player_index=0, season_year=2025, league="KBO", team="서울 블루웨일즈", record_type="투수",
             games=27, games_started=27, innings_pitched="158.2", wins=10, losses=7, saves=0, holds=0,
             pitch_strikeouts=136, pitch_walks=39, era=3.62, whip=1.24),
        dict(player_index=1, season_year=2025, league="KBO", team="부산 마린스", record_type="타자",
             games=118, plate_appearances=455, at_bats=402, hits=116, home_runs=14, rbi=63, walks=41,
             strikeouts=72, stolen_bases=2, avg=0.289, obp=0.361, slg=0.448, ops=0.809),
        dict(player_index=2, season_year=2025, league="KBO", team="대구 썬더스", record_type="타자",
             games=132, plate_appearances=552, at_bats=493, hits=145, home_runs=9, rbi=58, walks=46,
             strikeouts=81, stolen_bases=18, avg=0.294, obp=0.365, slg=0.411, ops=0.776),
        dict(player_index=0, season_year=2024, league="KBO", team="서울 블루웨일즈", record_type="투수",
             games=25, games_started=25, innings_pitched="142.1", wins=8, losses=8, pitch_strikeouts=118,
             pitch_walks=42, era=3.98, whip=1.31),
        dict(player_index=0, season_year=2026, league="KBO", team="서울 블루웨일즈", record_type="투수",
             games=29, games_started=29, innings_pitched="165.0", wins=13, losses=6, pitch_strikeouts=151,
             pitch_walks=35, era=3.44, whip=1.18),
        dict(player_index=1, season_year=2024, league="KBO", team="부산 마린스", record_type="타자",
             games=105, plate_appearances=390, at_bats=345, hits=96, home_runs=11, rbi=49, walks=34,
             strikeouts=68, stolen_bases=1, avg=0.278, obp=0.349, slg=0.420, ops=0.769),
        dict(player_index=1, season_year=2026, league="KBO", team="부산 마린스", record_type="타자",
             games=125, plate_appearances=490, at_bats=431, hits=130, home_runs=19, rbi=76, walks=45,
             strikeouts=74, stolen_bases=3, avg=0.302, obp=0.375, slg=0.482, ops=0.857),
        dict(player_index=2, season_year=2024, league="KBO", team="대구 썬더스", record_type="타자",
             games=120, plate_appearances=480, at_bats=431, hits=121, home_runs=6, rbi=48, walks=38,
             strikeouts=77, stolen_bases=14, avg=0.281, obp=0.351, slg=0.395, ops=0.746),
        dict(player_index=2, season_year=2026, league="KBO", team="대구 썬더스", record_type="타자",
             games=134, plate_appearances=565, at_bats=501, hits=151, home_runs=12, rbi=65, walks=49,
             strikeouts=79, stolen_bases=22, avg=0.301, obp=0.378, slg=0.438, ops=0.816),
        dict(player_index=3, season_year=2025, league="KBO", team="인천 스카이호크스", record_type="타자",
             games=108, plate_appearances=420, at_bats=365, hits=102, home_runs=18, rbi=61, walks=43,
             strikeouts=91, stolen_bases=7, avg=0.279, obp=0.365, slg=0.482, ops=0.847),
        dict(player_index=4, season_year=2025, league="KBO", team="광주 타이드", record_type="투수",
             games=38, games_started=2, innings_pitched="68.2", wins=4, losses=3, saves=2, holds=11,
             pitch_strikeouts=72, pitch_walks=29, era=3.41, whip=1.27),
    ]
    for item in stat_seeds:
        player_id = player_ids[item.pop("player_index")]
        row = {**item, "player_id": player_id,
               "notes": "가상 시즌 기록 · 초기 포트폴리오 데모 데이터",
               "data_source": "demo_seed_v052"}
        with connect(db_path) as conn:
            exists = conn.execute(
                """SELECT 1 FROM player_season_stats
                   WHERE player_id=? AND season_year=? AND league=? AND team=? AND record_type=?""",
                (player_id, row["season_year"], row["league"], row["team"], row["record_type"]),
            ).fetchone()
        if not exists:
            repo.add_season_stat(row, db_path)
            counts["created_stats"] += 1

    # 핵심 선수들의 기본 계약 샘플을 누락된 경우에만 복구한다.
    contract_seeds = [
        (0, "에이전시 위임 계약", "BATTERY", -400, 330, "체결", None, None),
        (0, "선수-구단 계약", "서울 블루웨일즈", -400, 45, "체결", 300_000_000, "KRW"),
        (1, "에이전시 위임 계약", "BATTERY", -700, 20, "체결", None, None),
        (2, "선수-구단 계약", "대구 썬더스", -200, 520, "체결", 180_000_000, "KRW"),
        (3, "에이전시 위임 계약", "BATTERY", 0, 365, "협상중", None, None),
        (1, "선수-구단 계약", "부산 마린스", -1200, -30, "만료", 250_000_000, "KRW"),
    ]
    for i, ctype, party, start_offset, end_offset, status, amount, currency in contract_seeds:
        player_id = player_ids[i]
        with connect(db_path) as conn:
            exists = conn.execute(
                "SELECT 1 FROM contracts WHERE player_id=? AND contract_type=? AND counterparty=? AND contract_status=?",
                (player_id, ctype, party, status),
            ).fetchone()
        if not exists:
            repo.add_contract(dict(
                player_id=player_id, contract_type=ctype, counterparty=party,
                start_date=_d(start_offset), end_date=_d(end_offset), contract_status=status,
                contract_amount=amount, currency=currency,
                notes="가상 초기 데모 계약 기록 · 실제 계약이 아님",
            ), db_path)
            counts["created_contracts"] += 1

    activity_seeds = [
        (0, "구단 미팅", -10, "가상 데이터: 시즌 후 선수 관리 방향 논의", "한지민", "재계약 조건 초안 작성", 5),
        (1, "전화/이메일", -6, "가상 데이터: 위임 계약 갱신 의사 확인", "한지민", "갱신 계약서 발송", 3),
        (3, "계약 협상", -3, "가상 데이터: 위임 계약 조건 1차 협의", "오세준", "2차 협상 일정 조율", 7),
        (4, "선수 면담", -2, "가상 데이터: 에이전시 소개 및 향후 계획 공유", "한지민", "가족 면담 일정 확인", 10),
        (5, "기타", -1, "가상 데이터: 선수 기본 이력 및 향후 계획 확인", "오세준", None, None),
    ]
    for i, activity_type, offset, description, agent, next_action, next_offset in activity_seeds:
        player_id = player_ids[i]
        with connect(db_path) as conn:
            exists = conn.execute(
                "SELECT 1 FROM activities WHERE player_id=? AND activity_type=? AND description=?",
                (player_id, activity_type, description),
            ).fetchone()
        if not exists:
            repo.add_activity(dict(
                player_id=player_id, activity_type=activity_type, activity_date=_d(offset),
                description=description, assigned_agent=agent, next_action=next_action,
                next_action_date=_d(next_offset) if next_offset is not None else None,
            ), db_path)
            counts["created_activities"] += 1

    # 초기 데모 스폰서와 제휴 기록도 중복 없이 복구한다.
    sponsor_seeds = [
        dict(company_name="그랜드 스포츠웨어", industry="스포츠 의류", contact_name="김민정",
             email="partner1@example.test", notes="가상 기업 데이터"),
        dict(company_name="필드웨이브", industry="스포츠 음료", contact_name="이도윤",
             email="partner2@example.test", notes="가상 기업 데이터"),
    ]
    sponsor_ids: list[int] = []
    for sponsor in sponsor_seeds:
        with connect(db_path) as conn:
            existing = conn.execute(
                "SELECT sponsor_id FROM sponsors WHERE company_name=? COLLATE NOCASE",
                (sponsor["company_name"],),
            ).fetchone()
        sponsor_ids.append(int(existing["sponsor_id"]) if existing else repo.add_sponsor(sponsor, db_path))

    sponsorship_seeds = [
        (0, 0, "시즌 공식 의류 협업", "용품 후원", -30, 335, "체결", 12_000_000,
         "시즌 촬영 1회, 공식 행사 1회"),
        (1, 1, "브랜드 콘텐츠 협업 제안", "콘텐츠 제작", 15, 120, "협상중", 5_000_000,
         "SNS 콘텐츠 2건"),
    ]
    for player_index, sponsor_index, title, deal_type, start_offset, end_offset, status, amount, deliverables in sponsorship_seeds:
        player_id, sponsor_id = player_ids[player_index], sponsor_ids[sponsor_index]
        with connect(db_path) as conn:
            exists = conn.execute(
                "SELECT 1 FROM sponsorship_deals WHERE player_id=? AND sponsor_id=? AND deal_title=?",
                (player_id, sponsor_id, title),
            ).fetchone()
        if not exists:
            repo.add_sponsorship_deal(dict(
                player_id=player_id, sponsor_id=sponsor_id, deal_title=title,
                deal_type=deal_type, start_date=_d(start_offset), end_date=_d(end_offset),
                deal_status=status, deal_amount=amount, currency="KRW",
                deliverables=deliverables, notes="가상 데모 계약 데이터 · 실제 계약이 아님",
            ), db_path)
            counts["created_sponsorship_deals"] += 1

    return counts
