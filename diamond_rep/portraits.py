"""AI-generated fictional baseball player portrait assets."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

PORTRAIT_DIR = Path(__file__).resolve().parent.parent / "assets" / "players"
PLAYER_PORTRAIT_LABELS = {
    f"portrait_{i:02d}": f"가상 선수 이미지 {i:02d}" for i in range(1, 16)
}
PLAYER_PORTRAIT_KEYS = tuple(PLAYER_PORTRAIT_LABELS)


def portrait_path(portrait_key: str | None) -> Path | None:
    """Return a known local portrait path; reject unknown keys."""
    if portrait_key not in PLAYER_PORTRAIT_LABELS:
        return None
    path = PORTRAIT_DIR / f"{portrait_key}.jpg"
    return path if path.is_file() else None


@lru_cache(maxsize=16)
def portrait_data_uri(portrait_key: str | None) -> str | None:
    """Return a cached data URI for embedding a local portrait in custom HTML."""
    path = portrait_path(portrait_key)
    if path is None:
        return None
    import base64

    encoded = base64.b64encode(path.read_bytes()).decode("ascii")
    return f"data:image/jpeg;base64,{encoded}"
