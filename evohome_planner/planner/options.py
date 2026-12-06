"""App options and paths.

In Home Assistant the Supervisor writes the options to /data/options.json.
For local tests, PLANNER_DATA_DIR points to another folder.
"""

from __future__ import annotations

from dataclasses import dataclass
import json
import os
from pathlib import Path

DURATIONS = {"30m": 30, "1h": 60, "2h": 120, "3h": 180, "4h": 240}
DEFAULT_DURATION = "3h"


def data_dir() -> Path:
    return Path(os.environ.get("PLANNER_DATA_DIR", "/data"))


@dataclass(frozen=True)
class Options:
    username: str
    password: str = ""
    default_duration_minutes: int = DURATIONS[DEFAULT_DURATION]
    log_level: str = "info"

    def __repr__(self) -> str:  # never show the password in logs
        return (
            f"Options(username={'set' if self.username else 'empty'}, "
            f"password={'set' if self.password else 'empty'}, "
            f"default_duration_minutes={self.default_duration_minutes}, "
            f"log_level={self.log_level})"
        )


def load(path: Path | None = None) -> Options:
    """Read the options; missing or unknown values fall back to defaults."""
    path = path or data_dir() / "options.json"
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raw = {}
    if not isinstance(raw, dict):
        raw = {}
    level = str(raw.get("log_level") or "info").lower()
    return Options(
        username=str(raw.get("username") or "").strip(),
        password=str(raw.get("password") or ""),
        default_duration_minutes=DURATIONS.get(
            str(raw.get("default_duration")), DURATIONS[DEFAULT_DURATION]
        ),
        log_level=level if level in ("debug", "info", "warning", "error") else "info",
    )
