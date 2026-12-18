"""공통 상수: 선수 관리 상태, 계약 및 업무 선택지, 컬럼 라벨."""

PLAYER_STATUSES = ["관리 중", "관리 종료"]
PLAYER_STATUS_ACTIVE = "관리 중"
PLAYER_STATUS_CLOSED = "관리 종료"

POSITIONS = ["투수", "포수", "1루수", "2루수", "3루수", "유격수",
             "좌익수", "중견수", "우익수", "지명타자", "내야수", "외야수"]
BATS = ["우타", "좌타", "양타"]
THROWS = ["우투", "좌투"]
LEAGUES = ["KBO", "MLB", "NPB", "CPBL", "마이너리그", "독립리그", "아마추어", "기타"]
STAT_RECORD_TYPES = ["타자", "투수"]

CONTRACT_TYPES = ["에이전시 위임 계약", "선수-구단 계약"]
CONTRACT_STATUSES = ["협상중", "체결", "만료", "해지"]
CONTRACT_ACTIVE = "체결"
CURRENCIES = ["KRW", "USD", "JPY"]
EXPIRING_DAYS = 90  # 계약 만료 예정 기준(일)

ACTIVITY_TYPES = ["전화/이메일", "선수 면담", "구단 미팅", "계약 협상", "기타"]

TASK_STATUSES = ["대기", "진행 중", "완료", "보류"]
TASK_PRIORITIES = ["높음", "보통", "낮음"]
TASK_STATUS_TONES = {"대기": "neutral", "진행 중": "info", "완료": "success", "보류": "muted"}
TASK_PRIORITY_TONES = {"높음": "danger", "보통": "info", "낮음": "muted"}

PLAYER_LABELS = {
    "player_id": "ID", "name": "이름", "birth_date": "생년월일", "nationality": "국적",
    "position": "포지션", "bats": "타", "throws": "투", "height_cm": "키(cm)",
    "weight_kg": "몸무게(kg)", "current_team": "소속 구단",
    "league": "리그", "agency_status": "관리 상태", "career": "주요 경력",
    "assigned_agent": "담당 에이전트", "notes": "메모", "portrait_key": "프로필 이미지",
}
CONTRACT_LABELS = {
    "contract_id": "ID", "player_id": "선수 ID", "player_name": "선수",
    "contract_type": "계약 유형", "counterparty": "계약 상대방", "start_date": "시작일",
    "end_date": "종료일", "contract_status": "상태", "contract_amount": "금액",
    "currency": "통화", "notes": "메모", "days_left": "남은 일수",
}
ACTIVITY_LABELS = {
    "activity_id": "ID", "player_name": "선수", "activity_type": "유형",
    "activity_date": "날짜", "description": "내용", "assigned_agent": "담당자",
    "next_action": "다음 업무", "next_action_date": "예정일",
}


# v0.4: 에이전트 및 스폰서십 관리
AGENT_CERTIFICATION_STATUSES = ["미등록", "신청 준비", "심사 중", "인증 정보 등록", "만료 정보 등록"]
AGENT_STATUSES = ["활동", "비활동"]
SPONSORSHIP_TYPES = ["광고 출연", "브랜드 홍보", "용품 후원", "행사 참여", "콘텐츠 제작", "기타"]
SPONSORSHIP_STATUSES = ["제안", "협상중", "체결", "완료", "해지"]
