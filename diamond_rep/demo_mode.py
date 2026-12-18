"""Streamlit Cloud 시연 배포용 데모 모드.

배포 패키지의 app.py가 BATTERY_DEMO 환경 변수를 기본값 "1"로 설정하므로,
그냥 실행하면 시연 모드로 켜진다. 로컬에서 일반 모드로 쓰려면
BATTERY_DEMO=0 으로 실행한다.

시연 모드 동작:
- 시연 DB(data/battery_demo.db)가 없으면 한도윤 포함 시연 데이터를
  실행일 기준 상대 날짜로 자동 생성한다. 클라우드가 재시작돼 파일이
  사라져도 다음 실행 때 다시 만들어진다.
- 시연 DB가 이미 있으면 재생성하지 않는다(시연 중 변경 보존).
- 외부 AI 호출을 하지 않고 API 키도 읽지 않는다.
"""
from __future__ import annotations

import os
import sqlite3
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEMO_DB_PATH = PROJECT_ROOT / "data" / "battery_demo.db"

DEMO_BANNER = (
    "시연용 가상 데이터입니다. 실제 선수·구단·계약이 아니며, "
    "입력한 내용은 서버 재시작 시 초기화될 수 있습니다."
)
AI_DISABLED_MESSAGE = (
    "시연 버전에서는 AI가 비활성화되어 있습니다. "
    "공개 링크에서 API 키가 사용되는 것을 막기 위한 조치이며, "
    "계산 결과와 근거 자료는 그대로 확인할 수 있습니다."
)

_TRUE = {"1", "true", "yes", "on"}
_FALSE = {"0", "false", "no", "off", ""}


def is_demo_mode() -> bool:
    """BATTERY_DEMO 환경 변수로 시연 모드 여부를 판단한다.

    라이브러리 기본값은 꺼짐이다. 배포 패키지의 app.py가 실행 시
    기본값 "1"을 넣어주므로, 배포본을 그냥 실행하면 시연 모드가 된다.
    """
    return os.environ.get("BATTERY_DEMO", "").strip().lower() in _TRUE


def ai_enabled() -> bool:
    """시연 모드에서는 외부 AI 호출을 하지 않는다."""
    return not is_demo_mode()


def demo_db_path() -> Path:
    """시연 DB 경로. DIAMOND_REP_DB가 demo 파일을 가리키면 그 경로를 쓴다."""
    env = os.environ.get("DIAMOND_REP_DB", "").strip()
    if env and "demo" in Path(env).name.lower():
        path = Path(env)
        return path if path.is_absolute() else PROJECT_ROOT / path
    return DEMO_DB_PATH


def _demo_db_ready(path: Path) -> bool:
    """시연 DB가 이미 만들어져 주인공 선수가 있는지 확인한다."""
    if not path.exists() or path.stat().st_size == 0:
        return False
    try:
        with sqlite3.connect(path) as conn:
            row = conn.execute(
                "SELECT COUNT(*) FROM players WHERE name = '한도윤'"
            ).fetchone()
        return bool(row and row[0])
    except sqlite3.Error:
        return False


def ensure_demo_database(force: bool = False) -> dict:
    """시연 DB가 없으면 만들고, 있으면 그대로 둔다.

    force=True면 처음 상태로 다시 만든다(초기화 버튼용).
    반환값에 created 여부와 DB 경로를 담는다.
    """
    path = demo_db_path()
    os.environ["DIAMOND_REP_DB"] = str(path)
    if not force and _demo_db_ready(path):
        return {"created": False, "db_path": str(path)}
    from .demo_presentation import build_demo_database

    summary = build_demo_database(path)
    return {"created": True, "db_path": str(path), "summary": summary}


def initialize_for_deploy() -> dict:
    """앱 시작 시 데이터 준비. 시연 모드면 시연 DB를 보장한다."""
    if is_demo_mode():
        result = ensure_demo_database()
        return {"demo_mode": True, **result}
    from .startup import initialize_app_data

    return {"demo_mode": False, **initialize_app_data()}
