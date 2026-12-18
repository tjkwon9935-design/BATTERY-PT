"""SQLite 연결 및 스키마 관리."""
from __future__ import annotations

import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path


DEFAULT_DB_PATH = Path(__file__).resolve().parent.parent / "data" / "diamond_rep.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS app_metadata (
    meta_key      TEXT PRIMARY KEY,
    meta_value    TEXT NOT NULL,
    updated_at    TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);

CREATE TABLE IF NOT EXISTS players (
    player_id      INTEGER PRIMARY KEY AUTOINCREMENT,
    name           TEXT NOT NULL,
    original_name  TEXT,
    birth_date     TEXT,
    nationality    TEXT,
    position       TEXT,
    bats           TEXT,
    throws         TEXT,
    height_cm      REAL,
    weight_kg      REAL,
    current_team   TEXT,
    league         TEXT,
    agency_status  TEXT NOT NULL DEFAULT '관리 중',
    career         TEXT,
    assigned_agent TEXT,
    notes          TEXT,
    portrait_key   TEXT,
    is_synthetic   INTEGER NOT NULL DEFAULT 0,
    synthetic_code TEXT,
    created_at     TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);

CREATE TABLE IF NOT EXISTS contracts (
    contract_id     INTEGER PRIMARY KEY AUTOINCREMENT,
    player_id       INTEGER NOT NULL REFERENCES players(player_id) ON DELETE CASCADE,
    contract_type   TEXT NOT NULL,
    counterparty    TEXT,
    start_date      TEXT,
    end_date        TEXT,
    contract_status TEXT NOT NULL DEFAULT '협상중',
    contract_amount REAL,
    currency        TEXT,
    notes           TEXT
);

CREATE TABLE IF NOT EXISTS activities (
    activity_id      INTEGER PRIMARY KEY AUTOINCREMENT,
    player_id        INTEGER NOT NULL REFERENCES players(player_id) ON DELETE CASCADE,
    activity_type    TEXT NOT NULL,
    activity_date    TEXT NOT NULL,
    description      TEXT,
    assigned_agent   TEXT,
    next_action      TEXT,
    next_action_date TEXT
);

CREATE TABLE IF NOT EXISTS tasks (
    task_id           INTEGER PRIMARY KEY AUTOINCREMENT,
    player_id         INTEGER NOT NULL REFERENCES players(player_id) ON DELETE CASCADE,
    source_activity_id INTEGER UNIQUE REFERENCES activities(activity_id) ON DELETE SET NULL,
    title             TEXT NOT NULL,
    description       TEXT,
    due_date          TEXT,
    priority          TEXT NOT NULL DEFAULT '보통',
    task_status       TEXT NOT NULL DEFAULT '대기',
    assigned_agent    TEXT,
    created_at        TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    completed_at      TEXT
);

CREATE INDEX IF NOT EXISTS idx_players_status    ON players(agency_status);
CREATE INDEX IF NOT EXISTS idx_contracts_player  ON contracts(player_id);
CREATE INDEX IF NOT EXISTS idx_contracts_end     ON contracts(end_date);
CREATE INDEX IF NOT EXISTS idx_activities_player ON activities(player_id);
CREATE INDEX IF NOT EXISTS idx_activities_date   ON activities(activity_date);
CREATE INDEX IF NOT EXISTS idx_tasks_player       ON tasks(player_id);
CREATE INDEX IF NOT EXISTS idx_tasks_due          ON tasks(due_date);
CREATE INDEX IF NOT EXISTS idx_tasks_status       ON tasks(task_status);

CREATE TABLE IF NOT EXISTS player_season_stats (
    stat_id              INTEGER PRIMARY KEY AUTOINCREMENT,
    player_id            INTEGER NOT NULL REFERENCES players(player_id) ON DELETE CASCADE,
    season_year          INTEGER NOT NULL,
    league               TEXT NOT NULL,
    team                 TEXT NOT NULL DEFAULT '',
    record_type          TEXT NOT NULL,
    games                INTEGER,
    plate_appearances    INTEGER,
    at_bats              INTEGER,
    hits                 INTEGER,
    home_runs            INTEGER,
    rbi                  INTEGER,
    walks                INTEGER,
    strikeouts           INTEGER,
    stolen_bases         INTEGER,
    runs_scored          INTEGER,
    doubles              INTEGER,
    triples              INTEGER,
    hit_by_pitch         INTEGER,
    sacrifice_flies      INTEGER,
    sacrifice_hits       INTEGER,
    avg                  REAL,
    obp                  REAL,
    slg                  REAL,
    ops                  REAL,
    games_started        INTEGER,
    innings_pitched      TEXT,
    wins                 INTEGER,
    losses               INTEGER,
    saves                INTEGER,
    holds                INTEGER,
    pitch_strikeouts     INTEGER,
    pitch_walks          INTEGER,
    hits_allowed         INTEGER,
    earned_runs          INTEGER,
    home_runs_allowed    INTEGER,
    era                  REAL,
    whip                 REAL,
    notes                TEXT,
    data_source          TEXT NOT NULL DEFAULT 'manual',
    created_at           TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    UNIQUE(player_id, season_year, league, team, record_type)
);

CREATE INDEX IF NOT EXISTS idx_player_stats_player ON player_season_stats(player_id);
CREATE INDEX IF NOT EXISTS idx_player_stats_season ON player_season_stats(season_year);

-- v0.4: agency personnel and sponsorship operations
CREATE TABLE IF NOT EXISTS agents (
    agent_id            INTEGER PRIMARY KEY AUTOINCREMENT,
    name                TEXT NOT NULL UNIQUE COLLATE NOCASE,
    email               TEXT,
    phone               TEXT,
    certification_body  TEXT,
    certification_id    TEXT,
    certification_status TEXT NOT NULL DEFAULT '미등록',
    agent_status        TEXT NOT NULL DEFAULT '활동',
    specialties         TEXT,
    notes               TEXT,
    portrait_key        TEXT,
    created_at          TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);

CREATE TABLE IF NOT EXISTS sponsors (
    sponsor_id      INTEGER PRIMARY KEY AUTOINCREMENT,
    company_name    TEXT NOT NULL UNIQUE COLLATE NOCASE,
    industry        TEXT,
    contact_name    TEXT,
    email           TEXT,
    phone           TEXT,
    website         TEXT,
    notes           TEXT,
    created_at      TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);

CREATE TABLE IF NOT EXISTS sponsorship_deals (
    deal_id         INTEGER PRIMARY KEY AUTOINCREMENT,
    player_id       INTEGER NOT NULL REFERENCES players(player_id) ON DELETE CASCADE,
    sponsor_id      INTEGER NOT NULL REFERENCES sponsors(sponsor_id) ON DELETE RESTRICT,
    deal_title      TEXT NOT NULL,
    deal_type       TEXT NOT NULL,
    start_date      TEXT,
    end_date        TEXT,
    deal_status     TEXT NOT NULL DEFAULT '제안',
    deal_amount     REAL,
    currency        TEXT,
    deliverables    TEXT,
    notes           TEXT,
    created_at      TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);

CREATE INDEX IF NOT EXISTS idx_agents_status ON agents(agent_status);

-- v0.8.4: 에이전트별 자격·인증 이력(시연용/사용자 등록 자료)을 별도 관리한다.
CREATE TABLE IF NOT EXISTS agent_certifications (
    agent_certification_id INTEGER PRIMARY KEY AUTOINCREMENT,
    agent_id               INTEGER NOT NULL REFERENCES agents(agent_id) ON DELETE CASCADE,
    certification_name    TEXT NOT NULL,
    issuing_organization   TEXT NOT NULL,
    certification_number   TEXT,
    issued_at              TEXT,
    expires_at             TEXT,
    certification_status   TEXT NOT NULL DEFAULT '등록',
    notes                  TEXT,
    demo_code              TEXT UNIQUE,
    created_at             TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);
CREATE INDEX IF NOT EXISTS idx_agent_certifications_agent
    ON agent_certifications(agent_id, issued_at);

CREATE INDEX IF NOT EXISTS idx_sponsors_name ON sponsors(company_name);
CREATE INDEX IF NOT EXISTS idx_sponsorship_player ON sponsorship_deals(player_id);
CREATE INDEX IF NOT EXISTS idx_sponsorship_sponsor ON sponsorship_deals(sponsor_id);
CREATE INDEX IF NOT EXISTS idx_sponsorship_dates ON sponsorship_deals(end_date);



-- v0.5.5: same-league/role contract comparables and saved valuation snapshots.
CREATE TABLE IF NOT EXISTS contract_comparables (
    comparable_id       INTEGER PRIMARY KEY AUTOINCREMENT,
    dataset_code        TEXT UNIQUE,
    comparable_label    TEXT NOT NULL,
    league              TEXT NOT NULL,
    season_year         INTEGER NOT NULL,
    role_group          TEXT NOT NULL,
    contract_type       TEXT NOT NULL DEFAULT '선수-구단 계약',
    contract_years      INTEGER NOT NULL DEFAULT 1,
    annual_value        REAL NOT NULL,
    currency            TEXT NOT NULL,
    data_status         TEXT NOT NULL DEFAULT '확인 필요',
    source_name         TEXT,
    source_url          TEXT,
    player_name         TEXT,
    team_name           TEXT,
    source_type         TEXT NOT NULL DEFAULT '수동 등록',
    amount_basis        TEXT NOT NULL DEFAULT '연간 기본 연봉',
    external_id         TEXT,
    source_retrieved_at TEXT,
    reference_player_id INTEGER REFERENCES players(player_id) ON DELETE CASCADE,
    reference_stat_id   INTEGER REFERENCES player_season_stats(stat_id) ON DELETE SET NULL,
    notes               TEXT,
    created_at          TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);
CREATE INDEX IF NOT EXISTS idx_comparables_scope
    ON contract_comparables(league, role_group, season_year, currency);

CREATE TABLE IF NOT EXISTS player_valuations (
    valuation_id             INTEGER PRIMARY KEY AUTOINCREMENT,
    player_id                INTEGER NOT NULL REFERENCES players(player_id) ON DELETE CASCADE,
    stat_id                  INTEGER,
    league                   TEXT NOT NULL,
    season_year              INTEGER NOT NULL,
    record_type              TEXT NOT NULL,
    role_group               TEXT NOT NULL,
    estimate_low             REAL NOT NULL,
    estimate_base            REAL NOT NULL,
    estimate_high            REAL NOT NULL,
    currency                 TEXT NOT NULL,
    comparable_count         INTEGER NOT NULL,
    performance_percentile   REAL,
    confidence_label         TEXT NOT NULL,
    evidence_label           TEXT NOT NULL,
    method_version           TEXT NOT NULL DEFAULT 'v0.5.5',
    method_notes             TEXT,
    comparable_ids_json      TEXT,
    comparables_snapshot_json TEXT,
    created_at               TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);
CREATE INDEX IF NOT EXISTS idx_player_valuations_player
    ON player_valuations(player_id, created_at);

-- v0.7.1: AI valuation review comments, linked to immutable valuation snapshots.
CREATE TABLE IF NOT EXISTS player_valuation_reviews (
    review_id          INTEGER PRIMARY KEY AUTOINCREMENT,
    valuation_id      INTEGER NOT NULL REFERENCES player_valuations(valuation_id) ON DELETE CASCADE,
    provider           TEXT NOT NULL,
    model              TEXT NOT NULL,
    review_markdown    TEXT NOT NULL,
    evidence_json      TEXT NOT NULL,
    created_at         TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);
CREATE INDEX IF NOT EXISTS idx_valuation_reviews_valuation
    ON player_valuation_reviews(valuation_id, created_at);

-- v0.6.0: AI-written negotiation reports with the exact evidence snapshot used.
CREATE TABLE IF NOT EXISTS ai_player_reports (
    report_id          INTEGER PRIMARY KEY AUTOINCREMENT,
    player_id          INTEGER NOT NULL REFERENCES players(player_id) ON DELETE CASCADE,
    stat_id            INTEGER,
    provider           TEXT NOT NULL,
    model              TEXT NOT NULL,
    report_title       TEXT NOT NULL,
    report_markdown    TEXT NOT NULL,
    evidence_json      TEXT NOT NULL,
    negotiation_json   TEXT,
    created_at         TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);
CREATE INDEX IF NOT EXISTS idx_ai_player_reports_player
    ON ai_player_reports(player_id, created_at);

-- v0.6.5: club negotiation records, offer history, and links to signed contracts.
CREATE TABLE IF NOT EXISTS negotiations (
    negotiation_id       INTEGER PRIMARY KEY AUTOINCREMENT,
    player_id            INTEGER NOT NULL REFERENCES players(player_id) ON DELETE CASCADE,
    club_name            TEXT NOT NULL,
    league               TEXT NOT NULL,
    currency             TEXT NOT NULL,
    status               TEXT NOT NULL DEFAULT '진행 중',
    start_date           TEXT NOT NULL,
    target_season        INTEGER,
    assigned_agent       TEXT,
    valuation_id         INTEGER REFERENCES player_valuations(valuation_id) ON DELETE SET NULL,
    valuation_low        REAL,
    valuation_base       REAL,
    valuation_high       REAL,
    valuation_season_year INTEGER,
    valuation_role_group  TEXT,
    valuation_comparable_count INTEGER,
    valuation_confidence_label TEXT,
    valuation_evidence_label TEXT,
    target_amount        REAL,
    minimum_amount       REAL,
    final_amount         REAL,
    final_contract_years INTEGER,
    final_start_date     TEXT,
    final_end_date       TEXT,
    outcome_notes        TEXT,
    notes                TEXT,
    linked_contract_id   INTEGER REFERENCES contracts(contract_id) ON DELETE SET NULL,
    created_at           TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    updated_at           TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);
CREATE INDEX IF NOT EXISTS idx_negotiations_player ON negotiations(player_id, start_date);
CREATE INDEX IF NOT EXISTS idx_negotiations_status ON negotiations(status, start_date);

CREATE TABLE IF NOT EXISTS negotiation_offers (
    offer_id          INTEGER PRIMARY KEY AUTOINCREMENT,
    negotiation_id    INTEGER NOT NULL REFERENCES negotiations(negotiation_id) ON DELETE CASCADE,
    sequence_no       INTEGER NOT NULL,
    proposal_date     TEXT NOT NULL,
    proposer          TEXT NOT NULL,
    annual_amount     REAL NOT NULL,
    contract_years    INTEGER NOT NULL DEFAULT 1,
    guaranteed_amount REAL,
    signing_bonus     REAL,
    conditions        TEXT,
    notes             TEXT,
    created_at        TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    UNIQUE(negotiation_id, sequence_no)
);
CREATE INDEX IF NOT EXISTS idx_negotiation_offers_history
    ON negotiation_offers(negotiation_id, proposal_date, sequence_no);

CREATE TABLE IF NOT EXISTS league_player_snapshots (
    snapshot_id       INTEGER PRIMARY KEY AUTOINCREMENT,
    provider          TEXT NOT NULL,
    producer          TEXT,
    league            TEXT NOT NULL,
    season_year       INTEGER NOT NULL,
    rows_json         TEXT NOT NULL,
    team_count        INTEGER NOT NULL DEFAULT 0,
    teams_with_data   INTEGER NOT NULL DEFAULT 0,
    coverage_complete INTEGER NOT NULL DEFAULT 0,
    source_urls_json  TEXT,
    team_errors_json  TEXT,
    fetched_at        TEXT NOT NULL,
    source_note       TEXT,
    UNIQUE(provider, league, season_year)
);
CREATE INDEX IF NOT EXISTS idx_league_snapshots_scope
    ON league_player_snapshots(league, season_year, provider);


-- v0.8.7: 사전 조사한 리그 연도별 평균(외부 API 호출 없이 로컬 DB에서 조회).
CREATE TABLE IF NOT EXISTS league_annual_averages (
    league          TEXT NOT NULL,
    season_year     INTEGER NOT NULL,
    record_type     TEXT NOT NULL CHECK(record_type IN ('타자', '투수')),
    metrics_json    TEXT NOT NULL,
    source_name     TEXT NOT NULL,
    source_url      TEXT NOT NULL,
    source_note     TEXT,
    team_count      INTEGER,
    reviewed_at     TEXT NOT NULL,
    PRIMARY KEY (league, season_year, record_type)
);
CREATE INDEX IF NOT EXISTS idx_league_annual_averages_scope
    ON league_annual_averages(league, season_year, record_type);

CREATE TABLE IF NOT EXISTS negotiation_events (
    event_id        INTEGER PRIMARY KEY AUTOINCREMENT,
    negotiation_id  INTEGER NOT NULL REFERENCES negotiations(negotiation_id) ON DELETE CASCADE,
    event_date      TEXT NOT NULL,
    event_type      TEXT NOT NULL,
    description     TEXT NOT NULL,
    created_at      TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);
CREATE INDEX IF NOT EXISTS idx_negotiation_events_history
    ON negotiation_events(negotiation_id, event_date, event_id);

-- 로드맵 v0.9.2: 자동 후속 업무 제안에 대한 사용자 결정(승인/무시) 기록.
-- 제안 자체는 실제 데이터에서 매번 계산하고, 결정만 저장해 중복 제안을 막는다.
-- 기존 테이블은 건드리지 않는 추가 전용 마이그레이션이다.
CREATE TABLE IF NOT EXISTS task_suggestion_decisions (
    dedupe_key      TEXT PRIMARY KEY,
    rule            TEXT NOT NULL,
    player_id       INTEGER REFERENCES players(player_id) ON DELETE CASCADE,
    status          TEXT NOT NULL CHECK(status IN ('승인', '무시')),
    created_task_id INTEGER REFERENCES tasks(task_id) ON DELETE SET NULL,
    reason          TEXT,
    decided_at      TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);
"""


def resolve_db_path(db_path: str | os.PathLike | None = None) -> Path:
    """우선순위: 인자 > 환경변수 DIAMOND_REP_DB > 기본 경로."""
    if db_path is not None:
        return Path(db_path)
    env = os.environ.get("DIAMOND_REP_DB")
    return Path(env) if env else DEFAULT_DB_PATH


@contextmanager
def connect(db_path: str | os.PathLike | None = None):
    """커넥션 컨텍스트. 정상 종료 시 commit, 예외 시 rollback."""
    path = resolve_db_path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db(db_path: str | os.PathLike | None = None) -> None:
    """스키마를 생성하고 이전 버전 데이터베이스를 현재 구조로 확장한다.

    기존 업무 데이터와 야구 기록을 보존하면서 필요한 컬럼과 테이블을 추가한다.
    v0.3.1에서는 선수 프로필 이미지 키를 추가하고 기존 선수에게 기본 이미지를 배정한다.
    v0.4.0에서는 에이전트, 스폰서 및 스폰서십 계약 테이블을 추가한다.
    v0.4.1에서는 에이전트 프로필 사진 키를 추가하고 지정된 담당자 사진을 연결한다.
    v0.5.3에서는 MLB 통계 수집 기능을 제거하고, 기존 데이터베이스의 레거시 데이터는 보존한다.
    v0.5.2에서는 가상 선수 식별자와 기록 검증용 원시 통계 컬럼을 추가한다.
    v0.5.3에서는 새 DB에서 외부 MLB 통계 연동 전용 필드를 생성하지 않으며, 기존 DB의 레거시 값은 삭제하지 않는다.
    v0.5.5에서는 계약 비교자료 및 선수 가치평가 스냅샷 테이블을 추가한다.
    v0.6.0에서는 AI 작성 협상 보고서와 생성 당시 근거 스냅샷을 저장한다.
    v0.6.5에서는 구단 협상·제안 이력, 결과 기록 및 체결 계약 연결 테이블을 추가한다.
    v0.7.1에서는 비교자료 출처 메타데이터와 AI 가치평가 검토 이력 테이블을 추가한다.
    v0.8.1에서는 SportQuanta 리그·시즌별 선수 기록 스냅샷과 데이터 제공자 정보를 저장한다.
    v0.8.3에서는 대규모 분석용 가상 데이터와 스카우팅 기능을 정리하고 기존 8명 CRM 데모 선수는 보존한다.
    v0.8.4에서는 에이전트 인증 이력과 선수별 1:1 계약 비교자료 연결 컬럼을 추가한다.
    v0.8.7에서는 사전 조사한 KBO·NPB·MLB 연도별 평균을 로컬 DB에 저장하고, 연도별 평균 비교는 외부 API를 호출하지 않는다.
    """
    with connect(db_path) as conn:
        conn.executescript(SCHEMA)

        league_snapshot_columns = {row[1] for row in conn.execute("PRAGMA table_info(league_player_snapshots)")}
        if "producer" not in league_snapshot_columns:
            conn.execute("ALTER TABLE league_player_snapshots ADD COLUMN producer TEXT")

        negotiation_columns = {row[1] for row in conn.execute("PRAGMA table_info(negotiations)")}
        negotiation_snapshot_columns = {
            "valuation_season_year": "INTEGER",
            "valuation_role_group": "TEXT",
            "valuation_comparable_count": "INTEGER",
            "valuation_confidence_label": "TEXT",
            "valuation_evidence_label": "TEXT",
        }
        for column, column_type in negotiation_snapshot_columns.items():
            if column not in negotiation_columns:
                conn.execute(f"ALTER TABLE negotiations ADD COLUMN {column} {column_type}")

        valuation_columns = {row[1] for row in conn.execute("PRAGMA table_info(player_valuations)")}
        if "comparables_snapshot_json" not in valuation_columns:
            conn.execute("ALTER TABLE player_valuations ADD COLUMN comparables_snapshot_json TEXT")

        comparable_columns = {row[1] for row in conn.execute("PRAGMA table_info(contract_comparables)")}
        comparable_migrations = {
            "player_name": "TEXT",
            "team_name": "TEXT",
            "source_type": "TEXT NOT NULL DEFAULT '수동 등록'",
            "amount_basis": "TEXT NOT NULL DEFAULT '연간 기본 연봉'",
            "external_id": "TEXT",
            "source_retrieved_at": "TEXT",
            "reference_player_id": "INTEGER REFERENCES players(player_id) ON DELETE CASCADE",
            "reference_stat_id": "INTEGER REFERENCES player_season_stats(stat_id) ON DELETE SET NULL",
        }
        for column, column_type in comparable_migrations.items():
            if column not in comparable_columns:
                conn.execute(f"ALTER TABLE contract_comparables ADD COLUMN {column} {column_type}")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_comparables_reference_player ON contract_comparables(reference_player_id)")
        conn.execute(
            """CREATE UNIQUE INDEX IF NOT EXISTS idx_comparables_v084_player_one_to_one
               ON contract_comparables(reference_player_id)
               WHERE reference_player_id IS NOT NULL AND dataset_code LIKE 'DEMO-PLAYER-V084-%'"""
        )

        # SQLite에는 CREATE TABLE IF NOT EXISTS가 기존 테이블 컬럼을 추가하지 않으므로
        # ALTER TABLE을 사용해 v0.1/v0.2 데이터베이스를 안전하게 확장한다.
        player_columns = {row[1] for row in conn.execute("PRAGMA table_info(players)")}
        if "height_cm" not in player_columns:
            conn.execute("ALTER TABLE players ADD COLUMN height_cm REAL")
        if "weight_kg" not in player_columns:
            conn.execute("ALTER TABLE players ADD COLUMN weight_kg REAL")
        if "portrait_key" not in player_columns:
            conn.execute("ALTER TABLE players ADD COLUMN portrait_key TEXT")
        if "is_synthetic" not in player_columns:
            conn.execute("ALTER TABLE players ADD COLUMN is_synthetic INTEGER NOT NULL DEFAULT 0")
        if "synthetic_code" not in player_columns:
            conn.execute("ALTER TABLE players ADD COLUMN synthetic_code TEXT")
        if "original_name" not in player_columns:
            conn.execute("ALTER TABLE players ADD COLUMN original_name TEXT")

        # 기존 8명 기본 데모 선수 식별자만 유지한다.
        conn.execute("""CREATE UNIQUE INDEX IF NOT EXISTS idx_players_synthetic_code
                        ON players(synthetic_code) WHERE synthetic_code IS NOT NULL""")

        # v0.8.3 정리: 분석용 360명 합성 선수만 제거한다. 초기 CRM 데모 8명(SEED-DEMO-*)은 보존한다.
        conn.execute(
            """DELETE FROM players
               WHERE (
                   COALESCE(is_synthetic, 0) = 1
                   AND (synthetic_code LIKE 'KBO-%' OR synthetic_code LIKE 'NPB-%' OR synthetic_code LIKE 'MLB-%')
               ) OR (
                   COALESCE(synthetic_code, '') NOT LIKE 'SEED-DEMO-%'
                   AND player_id IN (
                       SELECT player_id FROM player_season_stats
                       WHERE data_source = 'synthetic_generator_v052'
                   )
               )"""
        )
        conn.execute("DROP TABLE IF EXISTS synthetic_dataset_runs")
        conn.execute("DROP TABLE IF EXISTS scouting_reports")
        # 과거의 스카우팅 활동 이력은 삭제하지 않고 일반 활동으로 보존한다.
        conn.execute("UPDATE activities SET activity_type='기타' WHERE activity_type='스카우팅 활동'")
        # 영입 파이프라인 상태를 단순한 선수 관리 상태로 바꾼다.
        conn.execute("UPDATE players SET agency_status='관리 종료' WHERE agency_status='영입 종료'")
        conn.execute(
            """UPDATE players SET agency_status='관리 중'
               WHERE agency_status IN ('신규 발굴','정보 조사','접촉 완료','미팅 진행','계약 협상','영입 완료')
                  OR agency_status IS NULL OR TRIM(agency_status)=''"""
        )


        stat_columns = {row[1] for row in conn.execute("PRAGMA table_info(player_season_stats)")}
        if "data_source" not in stat_columns:
            conn.execute("ALTER TABLE player_season_stats ADD COLUMN data_source TEXT NOT NULL DEFAULT 'manual'")
        # v0.5.2: 원시 기록을 추가해 AVG/OBP/SLG/OPS 및 ERA/WHIP을 검증할 수 있게 한다.
        extra_stat_columns = {
            "runs_scored": "INTEGER",
            "doubles": "INTEGER",
            "triples": "INTEGER",
            "hit_by_pitch": "INTEGER",
            "sacrifice_flies": "INTEGER",
            "sacrifice_hits": "INTEGER",
            "hits_allowed": "INTEGER",
            "earned_runs": "INTEGER",
            "home_runs_allowed": "INTEGER",
        }
        for column, column_type in extra_stat_columns.items():
            if column not in stat_columns:
                conn.execute(f"ALTER TABLE player_season_stats ADD COLUMN {column} {column_type}")

        # 기존 선수에게는 고정된 순서로 가상 프로필 이미지를 배정한다.
        # 새 선수는 repository 계층에서 player_id 기준으로 자동 배정된다.
        conn.execute(
            """UPDATE players
               SET portrait_key = 'portrait_' || printf('%02d', ((player_id - 1) % 15) + 1)
               WHERE portrait_key IS NULL OR TRIM(portrait_key) = ''"""
        )

        conn.execute(
            """INSERT OR IGNORE INTO tasks
               (player_id, source_activity_id, title, due_date, priority, task_status, assigned_agent)
               SELECT player_id, activity_id, next_action, next_action_date, '보통', '대기', assigned_agent
               FROM activities
               WHERE next_action IS NOT NULL AND TRIM(next_action) <> ''"""
        )

        # v0.5.2: 기존 버전의 기본 데모 선수도 합성 데이터로 명확히 표시한다.
        # 이름뿐 아니라 기존 데모 데이터에만 사용된 가상 메모/구단 표식이 있을 때만 분류한다.
        demo_names = ("강시우", "윤태건", "서도현", "임재혁", "배준영", "조민석", "Marcus Lee", "문성우")
        placeholders = ",".join("?" for _ in demo_names)
        conn.execute(
            f"""UPDATE players
                SET is_synthetic = 1,
                    synthetic_code = 'SEED-DEMO-' || printf('%06d', player_id)
                WHERE COALESCE(is_synthetic, 0) = 0
                  AND synthetic_code IS NULL
                  AND name IN ({placeholders})
                  AND (COALESCE(career, '') LIKE '%가상%'
                       OR COALESCE(notes, '') LIKE '%가상%'
                       OR COALESCE(current_team, '') LIKE '%(가상)%')""",
            demo_names,
        )
        conn.execute(
            """UPDATE player_season_stats
                SET data_source = 'demo_seed_v052'
                WHERE data_source = 'manual'
                  AND player_id IN (SELECT player_id FROM players WHERE synthetic_code LIKE 'SEED-DEMO-%')"""
        )

        # v0.4.1: 에이전트 프로필 사진 키를 추가한다.
        agent_columns = {row[1] for row in conn.execute("PRAGMA table_info(agents)")}
        if "portrait_key" not in agent_columns:
            conn.execute("ALTER TABLE agents ADD COLUMN portrait_key TEXT")

        # 기존 선수의 담당자 이름을 에이전트 디렉터리에 가져온다. 인증 정보는 검증되지 않은 기본값으로 둔다.
        conn.execute(
            """INSERT OR IGNORE INTO agents (name)
               SELECT DISTINCT TRIM(assigned_agent) FROM players
               WHERE assigned_agent IS NOT NULL AND TRIM(assigned_agent) <> ''"""
        )

        # 사용자가 제공한 프로필 사진을 이름 기준으로 한 번만 연결한다.
        # 이미 수동으로 지정한 portrait_key는 덮어쓰지 않는다.
        conn.execute(
            "UPDATE agents SET portrait_key = 'agent_oh_sejun' "
            "WHERE TRIM(name) = '오세준' AND (portrait_key IS NULL OR TRIM(portrait_key) = '')"
        )
        conn.execute(
            "UPDATE agents SET portrait_key = 'agent_han_jimin' "
            "WHERE TRIM(name) = '한지민' AND (portrait_key IS NULL OR TRIM(portrait_key) = '')"
        )
