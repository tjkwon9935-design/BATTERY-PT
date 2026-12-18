"""v0.8.4 에이전트·협상·선수별 계약 비교자료 데모 시드."""
from __future__ import annotations

from datetime import date, timedelta

from . import negotiations as ng
from . import repository as repo
from .db import connect
from .valuation import LEAGUE_CURRENCY, infer_role_group
from .analytics import innings_to_outs

V084_DEMO_SEED_KEY = "demo_enrichment_v084"


def _d(offset: int) -> str:
    return (date.today() + timedelta(days=offset)).isoformat()


def _player_map(db_path=None) -> dict[str, dict]:
    players = repo.list_players(db_path=db_path)
    if players.empty:
        return {}
    return {str(row["name"]): row.to_dict() for _, row in players.iterrows()}


def _agency_contract_players(db_path=None) -> list[dict]:
    with connect(db_path) as conn:
        rows = conn.execute(
            """SELECT DISTINCT p.player_id, p.name, p.league, p.position, p.current_team,
                      p.assigned_agent, p.career, p.synthetic_code, p.is_synthetic
               FROM players p
               JOIN contracts c ON c.player_id = p.player_id
               WHERE c.contract_type = '에이전시 위임 계약'
                 AND c.contract_status = '체결'
                 AND COALESCE(p.agency_status, '') = '관리 중'
               ORDER BY p.name"""
        ).fetchall()
    return [dict(row) for row in rows]


def _simulated_annual_value(stat: dict, league: str) -> int | None:
    """선수 기록을 입력값으로 삼는 데모 산식. 실제 시장가격·환율 모델이 아니다."""
    currency = LEAGUE_CURRENCY.get(str(league))
    if currency is None:
        return None

    if str(stat.get("record_type")) == "타자":
        ops = float(stat.get("ops") or 0.0)
        home_runs = float(stat.get("home_runs") or 0.0)
        plate_appearances = float(stat.get("plate_appearances") or 0.0)
        krw_value = 100_000_000 + max(0.0, min(1.500, ops)) * 180_000_000
        krw_value += min(60.0, max(0.0, home_runs)) * 800_000
        krw_value += min(650.0, max(0.0, plate_appearances)) * 60_000
    else:
        era = float(stat.get("era") or 5.0)
        outs = innings_to_outs(stat.get("innings_pitched"))
        innings = (outs / 3.0) if outs is not None else 0.0
        strikeouts = float(stat.get("pitch_strikeouts") or 0.0)
        krw_value = 120_000_000 + max(0.0, min(5.5, 5.5 - era)) * 30_000_000
        krw_value += min(220.0, max(0.0, innings)) * 500_000
        krw_value += min(250.0, max(0.0, strikeouts)) * 200_000

    # 통화별 숫자 크기만 시연용으로 환산한다. 실제 환율이나 시장가치를 뜻하지 않는다.
    scale = {"KBO": 1.0, "NPB": 0.10, "MLB": 0.01}.get(str(league), 1.0)
    unit = {"KRW": 5_000_000, "JPY": 500_000, "USD": 50_000}[currency]
    scaled = krw_value * scale
    return int(round(scaled / unit) * unit)


def _seed_agent_certifications(db_path=None) -> int:
    seeds = [
        ("한지민", "선수 매니지먼트 실무 과정 수료(가상)", "BATTERY 교육센터(가상)",
         "DEMO-CERT-HJ-001", -420, 0,
         "선수 일정·커뮤니케이션·자료 관리 교육을 이수한 것으로 설정한 시연용 기록."),
        ("한지민", "스포츠 계약 검토 기초 과정(가상)", "BATTERY 교육센터(가상)",
         "DEMO-CERT-HJ-002", -250, 0,
         "계약 조건 검토 기초 교육을 표현하기 위한 가상 수료 정보."),
        ("오세준", "선수 커뮤니케이션 실무 과정 수료(가상)", "BATTERY 교육센터(가상)",
         "DEMO-CERT-OS-001", -390, 0,
         "선수 면담과 구단 연락 기록 관리를 표현하기 위한 가상 수료 정보."),
        ("오세준", "구단 협상 실무 워크숍(가상)", "BATTERY 교육센터(가상)",
         "DEMO-CERT-OS-002", -180, 0,
         "구단 제안 비교와 협상 기록 작성 교육을 표현하기 위한 가상 기록."),
    ]
    agent_lookup = {str(row["name"]): int(row["agent_id"]) for row in repo.list_agents(db_path=db_path).to_dict("records")}
    inserted = 0
    for name, cert_name, organization, code, issued_offset, expiry_offset, notes in seeds:
        agent_id = agent_lookup.get(name)
        if agent_id is None:
            continue
        with connect(db_path) as conn:
            exists = conn.execute(
                "SELECT 1 FROM agent_certifications WHERE demo_code = ?", (code,)
            ).fetchone()
        if exists:
            continue
        repo.add_agent_certification({
            "agent_id": agent_id,
            "certification_name": cert_name,
            "issuing_organization": organization,
            "certification_number": code,
            "issued_at": _d(issued_offset),
            "expires_at": _d(issued_offset + 365 * 3) if expiry_offset == 0 else _d(expiry_offset),
            "certification_status": "가상 데모",
            "notes": notes + " 실제 기관에서 발급된 자격·인증이 아닙니다.",
            "demo_code": code,
        }, db_path)
        inserted += 1
    return inserted


def _seed_agent_activities(db_path=None) -> int:
    players = _player_map(db_path)
    seeds = [
        ("한지민", "강시우", "선수 면담", -12,
         "[DEMO-ACT-V084-HJ-01] 시즌 종료 후 훈련 계획과 선수 측 요청사항을 확인했습니다.",
         "다음 시즌 계약 검토 자료 정리", 4),
        ("한지민", "윤태건", "구단 미팅", -5,
         "[DEMO-ACT-V084-HJ-02] 구단 담당자와 선수 기용 계획 및 계약 일정에 관한 의견을 교환했습니다.",
         "구단 제안 조건 요약 전달", 2),
        ("오세준", "서도현", "전화/이메일", -10,
         "[DEMO-ACT-V084-OS-01] 선수에게 최근 성적 자료와 다음 면담 일정을 전달했습니다.",
         "최근 시즌 기록 검토", 3),
        ("오세준", "임재혁", "계약 협상", -3,
         "[DEMO-ACT-V084-OS-02] 위임 계약 조건에 대한 선수 측 의견을 정리하고 후속 협의 항목을 확인했습니다.",
         "2차 협의 안건 작성", 5),
    ]
    inserted = 0
    for agent, player_name, activity_type, offset, description, next_action, next_offset in seeds:
        player = players.get(player_name)
        if player is None:
            continue
        with connect(db_path) as conn:
            exists = conn.execute(
                "SELECT 1 FROM activities WHERE description LIKE ?", (description.split("]", 1)[0] + "]%",)
            ).fetchone()
        if exists:
            continue
        repo.add_activity({
            "player_id": int(player["player_id"]),
            "activity_type": activity_type,
            "activity_date": _d(offset),
            "description": description + " (포트폴리오 시연용 가상 활동 기록)",
            "assigned_agent": agent,
            "next_action": next_action,
            "next_action_date": _d(next_offset),
        }, db_path)
        inserted += 1
    return inserted


def _seed_negotiations(db_path=None) -> tuple[int, int]:
    players = _player_map(db_path)
    samples = [
        {
            "code": "DEMO-NEG-V084-01", "player": "강시우", "club": "서울 블루웨일즈",
            "start": -32, "status": "진행 중", "target": 420_000_000, "minimum": 350_000_000,
            "offers": [("구단", 300_000_000, 2, -27, "선발 로테이션 역할 및 성과 옵션을 포함한 최초 제안."),
                       ("에이전시", 390_000_000, 2, -18, "보장 금액 상향을 요청한 역제안.")],
            "outcome": None,
        },
        {
            "code": "DEMO-NEG-V084-02", "player": "윤태건", "club": "부산 마린스",
            "start": -24, "status": "보류", "target": 320_000_000, "minimum": 260_000_000,
            "offers": [("구단", 220_000_000, 2, -20, "출전 경기 수와 포수 수비 기여를 반영한 구단 제안."),
                       ("에이전시", 300_000_000, 2, -15, "출전 기회와 보장 금액을 포함해 재검토를 요청.")],
            "outcome": "구단 예산 검토 이후 재협의하기로 하여 일시 보류한 시연 사례.",
        },
        {
            "code": "DEMO-NEG-V084-03", "player": "임재혁", "club": "인천 스카이호크스",
            "start": -40, "status": "계약 성사", "target": 280_000_000, "minimum": 230_000_000,
            "offers": [("구단", 190_000_000, 2, -34, "기본 연봉과 출전 관련 옵션을 제안."),
                       ("에이전시", 260_000_000, 2, -26, "선수의 최근 공격 성적을 반영해 역제안.")],
            "outcome": "보장 금액과 계약 기간에 합의한 것으로 설정한 가상 협상 결과.",
            "final": 250_000_000, "years": 2,
        },
        {
            "code": "DEMO-NEG-V084-04", "player": "배준영", "club": "광주 타이드",
            "start": -29, "status": "결렬", "target": 210_000_000, "minimum": 170_000_000,
            "offers": [("구단", 130_000_000, 1, -25, "역할 및 출전 기회에 대한 조건부 제안."),
                       ("에이전시", 185_000_000, 2, -19, "선수의 활용 계획과 계약 기간을 포함한 역제안.")],
            "outcome": "계약 기간과 보장 조건 차이를 좁히지 못해 종료한 것으로 설정한 가상 사례.",
        },
    ]
    inserted = 0
    offers_inserted = 0
    for sample in samples:
        player = players.get(sample["player"])
        if player is None or str(player.get("league") or "KBO") not in LEAGUE_CURRENCY:
            continue
        marker = f"[{sample['code']}]"
        with connect(db_path) as conn:
            exists = conn.execute("SELECT 1 FROM negotiations WHERE notes LIKE ?", (f"%{marker}%",)).fetchone()
        if exists:
            continue
        league = str(player.get("league") or "KBO")
        currency = LEAGUE_CURRENCY[league]
        negotiation_id = ng.create_negotiation({
            "player_id": int(player["player_id"]),
            "club_name": sample["club"],
            "league": league,
            "currency": currency,
            "start_date": _d(sample["start"]),
            "target_season": date.today().year + 1,
            "assigned_agent": str(player.get("assigned_agent") or ""),
            "target_amount": sample["target"],
            "minimum_amount": sample["minimum"],
            "notes": marker + " 포트폴리오 시연용 가상 구단 협상 자료이며 실제 협상 기록이 아닙니다.",
        }, db_path)
        inserted += 1
        for proposer, amount, years, offset, conditions in sample["offers"]:
            ng.add_offer(negotiation_id, {
                "proposal_date": _d(offset),
                "proposer": proposer,
                "annual_amount": amount,
                "contract_years": years,
                "conditions": conditions,
                "notes": "시연용 가상 제안 기록. 실제 구단 제안이 아닙니다.",
            }, db_path)
            offers_inserted += 1
        if sample["status"] == "계약 성사":
            ng.update_negotiation(negotiation_id, {
                "status": "계약 성사",
                "final_amount": sample["final"],
                "final_contract_years": sample["years"],
                "final_start_date": _d(20),
                "final_end_date": _d(20 + 365 * sample["years"]),
                "outcome_notes": sample["outcome"],
            }, db_path)
        else:
            ng.update_negotiation(negotiation_id, {
                "status": sample["status"],
                "outcome_notes": sample["outcome"] or "협상 진행 중인 가상 시연 사례.",
            }, db_path)
    return inserted, offers_inserted


def _seed_player_comparables(db_path=None) -> tuple[int, int]:
    """체결된 에이전시 위임 계약 선수마다 시즌 성적 기반 비교자료를 1건씩 연결한다."""
    from . import repository as repo

    inserted = 0
    skipped_no_stats = 0
    for player in _agency_contract_players(db_path):
        code = f"DEMO-PLAYER-V084-{int(player['player_id']):06d}"
        with connect(db_path) as conn:
            exists = conn.execute(
                "SELECT comparable_id FROM contract_comparables WHERE dataset_code = ?", (code,)
            ).fetchone()
        if exists:
            continue
        stats = repo.list_season_stats(player_id=int(player["player_id"]), db_path=db_path)
        if stats.empty:
            skipped_no_stats += 1
            continue
        stat = stats.sort_values(["season_year", "stat_id"], ascending=[False, False]).iloc[0].to_dict()
        league = str(stat.get("league") or player.get("league") or "")
        currency = LEAGUE_CURRENCY.get(league)
        annual_value = _simulated_annual_value(stat, league)
        if currency is None or annual_value is None or annual_value <= 0:
            skipped_no_stats += 1
            continue
        role_group = infer_role_group(player, str(stat.get("record_type")))
        metrics = (
            f"타자 OPS {float(stat.get('ops') or 0):.3f}, 홈런 {int(stat.get('home_runs') or 0)}개, "
            f"PA {int(stat.get('plate_appearances') or 0)}"
            if stat.get("record_type") == "타자" else
            f"투수 ERA {float(stat.get('era') or 0):.2f}, 이닝 {stat.get('innings_pitched') or '-'}, "
            f"탈삼진 {int(stat.get('pitch_strikeouts') or 0)}개"
        )
        repo.add_contract_comparable({
            "dataset_code": code,
            "comparable_label": f"{player['name']} · {int(stat['season_year'])}시즌 성적 연계 1:1 가상 계약자료",
            "league": league,
            "season_year": int(stat["season_year"]),
            "role_group": role_group,
            "contract_type": "선수-구단 계약(가상 시뮬레이션)",
            "contract_years": 2,
            "annual_value": annual_value,
            "currency": currency,
            "data_status": "시뮬레이션",
            "source_name": "BATTERY 선수별 1:1 데모 산식",
            "player_name": str(player["name"]),
            "team_name": str(stat.get("team") or player.get("current_team") or ""),
            "source_type": "선수별 1:1 가상 매칭",
            "amount_basis": "연간 기본 연봉",
            "reference_player_id": int(player["player_id"]),
            "reference_stat_id": int(stat["stat_id"]),
            "notes": (
                f"{player['name']}의 {int(stat['season_year'])}시즌 등록 성적({metrics})을 입력값으로 만든 가상 자료입니다. "
                "실제 선수 연봉·구단 계약·시장 거래를 나타내지 않습니다. 간단한 고정 가중치 데모 산식이며 실제 환율이나 시장가격 모델이 아닙니다."
            ),
        }, db_path)
        inserted += 1
    return inserted, skipped_no_stats


def seed_v084_demo_data(db_path=None) -> dict[str, int | bool]:
    """에이전트·협상·선수별 1:1 비교자료를 중복 없이 최초 1회 등록한다."""
    with connect(db_path) as conn:
        done = conn.execute(
            "SELECT 1 FROM app_metadata WHERE meta_key = ?", (V084_DEMO_SEED_KEY,)
        ).fetchone()
    if done:
        return {
            "already_initialized": True,
            "created_agent_certifications": 0,
            "created_agent_activities": 0,
            "created_negotiations": 0,
            "created_negotiation_offers": 0,
            "created_player_comparables": 0,
            "players_missing_stats": 0,
        }

    certs = _seed_agent_certifications(db_path)
    activities = _seed_agent_activities(db_path)
    negotiations, offers = _seed_negotiations(db_path)
    comparables, missing_stats = _seed_player_comparables(db_path)

    with connect(db_path) as conn:
        conn.execute(
            "INSERT OR IGNORE INTO app_metadata (meta_key, meta_value) VALUES (?, ?)",
            (V084_DEMO_SEED_KEY, "completed"),
        )
    return {
        "already_initialized": False,
        "created_agent_certifications": certs,
        "created_agent_activities": activities,
        "created_negotiations": negotiations,
        "created_negotiation_offers": offers,
        "created_player_comparables": comparables,
        "players_missing_stats": missing_stats,
    }
