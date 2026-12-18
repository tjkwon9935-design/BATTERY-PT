"""BATTERY agent profile photo assets supplied for the demo."""
from __future__ import annotations

from pathlib import Path

AGENT_PORTRAIT_DIR = Path(__file__).resolve().parent.parent / "assets" / "agents"
AGENT_PORTRAIT_LABELS = {
    "agent_oh_sejun": "오세준 프로필",
    "agent_han_jimin": "한지민 프로필",
}
AGENT_PORTRAIT_KEYS = tuple(AGENT_PORTRAIT_LABELS)

# The two named agents are mapped to the photos in the order supplied by the user.
DEFAULT_AGENT_PORTRAITS = {
    "오세준": "agent_oh_sejun",
    "한지민": "agent_han_jimin",
}


def default_agent_portrait_key(name: str | None) -> str | None:
    """Return the agreed demo portrait for a known agent name."""
    return DEFAULT_AGENT_PORTRAITS.get((name or "").strip())


def agent_portrait_path(portrait_key: str | None) -> Path | None:
    """Return a known local portrait path; reject unknown keys."""
    if portrait_key not in AGENT_PORTRAIT_LABELS:
        return None
    path = AGENT_PORTRAIT_DIR / f"{portrait_key}.webp"
    return path if path.is_file() else None
