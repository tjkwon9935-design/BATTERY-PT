"""계약 비교자료 CSV 가져오기와 검증 도구. 실제 출처 확인 자료는 수동/CSV로 등록한다."""
from __future__ import annotations

import csv
import io
from typing import Any

from .valuation import LEAGUE_CURRENCY



class ValuationSourceError(RuntimeError):
    """외부 계약·연봉 데이터 조회 또는 CSV 검증 오류."""


CSV_COLUMNS = [
    "comparable_label", "league", "season_year", "role_group", "contract_type",
    "contract_years", "annual_value", "currency", "data_status", "source_name",
    "source_url", "player_name", "team_name", "source_type", "amount_basis", "notes",
]


def import_comparables_csv(raw_bytes: bytes) -> tuple[list[dict[str, Any]], list[str]]:
    """출처·금액 기준을 포함한 CSV를 검증하고 등록 payload 목록으로 변환한다."""
    try:
        text = raw_bytes.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise ValuationSourceError("CSV는 UTF-8 인코딩으로 저장해 주세요.") from None
    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames:
        raise ValuationSourceError("CSV 헤더를 찾을 수 없습니다.")
    missing = [column for column in CSV_COLUMNS[:8] if column not in reader.fieldnames]
    if missing:
        raise ValuationSourceError("CSV 필수 열이 없습니다: " + ", ".join(missing))

    rows: list[dict[str, Any]] = []
    errors: list[str] = []
    for line_no, raw in enumerate(reader, start=2):
        try:
            league = str(raw.get("league", "")).strip().upper()
            currency = str(raw.get("currency", "")).strip().upper()
            if currency != LEAGUE_CURRENCY.get(league):
                raise ValueError("리그와 통화가 일치하지 않습니다.")
            status = str(raw.get("data_status") or "출처 확인").strip()
            if status not in {"시뮬레이션", "출처 확인", "확인 필요"}:
                raise ValueError("자료 상태는 시뮬레이션, 출처 확인, 확인 필요 중 하나여야 합니다.")
            source_name = str(raw.get("source_name") or "").strip()
            source_url = str(raw.get("source_url") or "").strip()
            if status == "출처 확인" and (not source_name or not source_url.startswith(("https://", "http://"))):
                raise ValueError("출처 확인 자료는 출처명과 http(s) URL이 필요합니다.")
            row = {
                "comparable_label": str(raw.get("comparable_label") or "").strip(),
                "league": league,
                "season_year": int(raw.get("season_year")),
                "role_group": str(raw.get("role_group") or "").strip(),
                "contract_type": str(raw.get("contract_type") or "선수-구단 계약").strip(),
                "contract_years": int(raw.get("contract_years") or 1),
                "annual_value": float(raw.get("annual_value")),
                "currency": currency,
                "data_status": status,
                "source_name": source_name or None,
                "source_url": source_url or None,
                "player_name": str(raw.get("player_name") or "").strip() or None,
                "team_name": str(raw.get("team_name") or "").strip() or None,
                "source_type": str(raw.get("source_type") or "CSV 가져오기").strip(),
                "amount_basis": str(raw.get("amount_basis") or "연간 기본 연봉").strip(),
                "notes": str(raw.get("notes") or "").strip() or None,
            }
            if not row["comparable_label"]:
                raise ValueError("자료 이름이 비어 있습니다.")
            if row["annual_value"] <= 0:
                raise ValueError("연간 금액은 0보다 커야 합니다.")
            if not 1900 <= row["season_year"] <= 2100 or not 1 <= row["contract_years"] <= 15:
                raise ValueError("시즌 또는 계약 기간 범위가 올바르지 않습니다.")
            if row["role_group"] not in {"타자", "선발 투수", "구원 투수", "투수(역할 미확인)"}:
                raise ValueError("선수 역할이 올바르지 않습니다.")
            rows.append(row)
        except (TypeError, ValueError) as exc:
            errors.append(f"{line_no}행: {exc}")
    return rows, errors


def csv_template_bytes() -> bytes:
    output = io.StringIO(newline="")
    writer = csv.DictWriter(output, fieldnames=CSV_COLUMNS)
    writer.writeheader()
    return output.getvalue().encode("utf-8-sig")
