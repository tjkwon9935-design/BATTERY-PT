"""SQLite DB 백업·복구 유틸리티 (v1.0.0).

앱을 실행하지 않고도 사용할 수 있도록 표준 라이브러리만 사용한다.
- 백업: SQLite 온라인 백업 API로 일관된 사본을 만들고 무결성을 검사한다.
- 복구: 백업 파일의 무결성과 필수 테이블을 먼저 검증하고, 현재 DB를
  안전 백업으로 남긴 뒤에만 교체한다. 검증에 실패하면 현재 DB를 건드리지 않는다.
"""
from __future__ import annotations

import os
import shutil
import sqlite3
from datetime import datetime
from pathlib import Path

from .db import resolve_db_path

REQUIRED_TABLES = {"players", "contracts", "tasks", "activities", "agents"}


class BackupError(RuntimeError):
    """백업·복구 검증 실패."""


def default_backup_dir(db_path: str | os.PathLike | None = None) -> Path:
    return resolve_db_path(db_path).parent / "backups"


def _integrity_ok(path: Path) -> bool:
    try:
        conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        try:
            row = conn.execute("PRAGMA integrity_check").fetchone()
        finally:
            conn.close()
    except sqlite3.Error:
        return False
    return bool(row) and row[0] == "ok"


def _tables(path: Path) -> set[str]:
    conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    try:
        return {r[0] for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table'")}
    finally:
        conn.close()


def validate_backup(path: str | os.PathLike) -> Path:
    """복구에 쓸 수 있는 백업인지 검증한다. 실패하면 BackupError."""
    backup = Path(path)
    if not backup.is_file():
        raise BackupError(f"백업 파일을 찾을 수 없습니다: {backup}")
    if not _integrity_ok(backup):
        raise BackupError(f"백업 파일 무결성 검사에 실패했습니다: {backup}")
    missing = REQUIRED_TABLES - _tables(backup)
    if missing:
        raise BackupError(
            f"BATTERY DB로 보이지 않습니다. 없는 테이블: {', '.join(sorted(missing))}")
    return backup


def backup_database(
    db_path: str | os.PathLike | None = None,
    backup_dir: str | os.PathLike | None = None,
) -> Path:
    """현재 DB를 타임스탬프 백업 파일로 복사하고 경로를 반환한다."""
    source = resolve_db_path(db_path)
    if not source.is_file():
        raise BackupError(f"DB 파일을 찾을 수 없습니다: {source}")
    target_dir = Path(backup_dir) if backup_dir else default_backup_dir(source)
    target_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    target = target_dir / f"diamond_rep-backup-{stamp}.db"
    suffix = 1
    while target.exists():
        suffix += 1
        target = target_dir / f"diamond_rep-backup-{stamp}-{suffix}.db"

    src = sqlite3.connect(f"file:{source}?mode=ro", uri=True)
    try:
        dst = sqlite3.connect(target)
        try:
            src.backup(dst)
        finally:
            dst.close()
    finally:
        src.close()
    if not _integrity_ok(target):
        target.unlink(missing_ok=True)
        raise BackupError("백업 파일 무결성 검사에 실패해 백업을 삭제했습니다.")
    return target


def restore_database(
    backup_path: str | os.PathLike,
    db_path: str | os.PathLike | None = None,
) -> Path:
    """검증된 백업으로 현재 DB를 교체한다.

    교체 전에 현재 DB를 backups/에 안전 백업으로 남긴다.
    반환값은 안전 백업 경로(현재 DB가 없었으면 교체된 DB 경로).
    """
    backup = validate_backup(backup_path)
    target = resolve_db_path(db_path)
    target.parent.mkdir(parents=True, exist_ok=True)

    safety: Path | None = None
    if target.is_file():
        safety = backup_database(target)

    tmp = target.with_suffix(target.suffix + ".restore-tmp")
    shutil.copyfile(backup, tmp)
    if not _integrity_ok(tmp):
        tmp.unlink(missing_ok=True)
        raise BackupError("복구 사본 무결성 검사에 실패해 현재 DB를 유지했습니다.")
    os.replace(tmp, target)
    # WAL/SHM 잔재가 새 DB와 섞이지 않도록 제거한다.
    for extra in (target.with_suffix(target.suffix + "-wal"),
                  target.with_suffix(target.suffix + "-shm")):
        extra.unlink(missing_ok=True)
    return safety if safety is not None else target


def list_backups(backup_dir: str | os.PathLike | None = None,
                 db_path: str | os.PathLike | None = None) -> list[Path]:
    directory = Path(backup_dir) if backup_dir else default_backup_dir(db_path)
    if not directory.is_dir():
        return []
    return sorted(directory.glob("diamond_rep-backup-*.db"), reverse=True)
