"""Runtime configuration for ChuanRadar.

The service is local-first.  All settings can come from environment variables
(prefix ``CHUANRADAR_``) or from a ``.env`` file in the project root.  A small
built-in ``.env`` reader keeps the dependency list tiny.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Mapping

PACKAGE_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = PACKAGE_DIR.parent


def load_dotenv(path: Path) -> dict[str, str]:
    """Read a very small subset of dotenv syntax. Existing env vars win."""
    values: dict[str, str] = {}
    if not path.is_file():
        return values
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return values
    for raw in lines:
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[len("export ") :].strip()
        if "=" not in line:
            continue
        key, _, val = line.partition("=")
        key = key.strip()
        val = val.strip()
        if len(val) >= 2 and val[0] == val[-1] and val[0] in "'\"":
            val = val[1:-1]
        if key:
            values[key] = val
    return values


VALID_MODES = ("auto", "heuristic", "llm")


def _as_int(value: str | int | None, default: int) -> int:
    try:
        return int(str(value))
    except (TypeError, ValueError):
        return default


def _as_float(value: str | float | None, default: float) -> float:
    try:
        return float(str(value))
    except (TypeError, ValueError):
        return default


@dataclass
class Config:
    host: str = "127.0.0.1"
    port: int = 8765
    db_path: str = str(PROJECT_ROOT / "data" / "radar.db")
    mode: str = "auto"  # auto | heuristic | llm
    llm_base: str = "https://api.deepseek.com/v1"
    llm_key: str = field(default="", repr=False)
    llm_model: str = "deepseek-chat"
    llm_timeout: float = 25.0
    max_text_chars: int = 2000
    max_batch: int = 40

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> "Config":
        values: dict[str, str] = dict(os.environ if env is None else env)
        # Only fill keys that are not already present, so real env vars win.
        for key, val in load_dotenv(PROJECT_ROOT / ".env").items():
            values.setdefault(key, val)

        def get(name: str, default: str = "") -> str:
            return values.get("CHUANRADAR_" + name, default)

        mode = get("MODE", "auto").strip().lower()
        if mode not in VALID_MODES:
            mode = "auto"

        # Never pick up unrelated provider credentials or endpoints.
        llm_key = get("LLM_KEY", "").strip()
        llm_base = (get("LLM_BASE", "").strip() or cls.llm_base).rstrip("/")

        return cls(
            host=get("HOST", "127.0.0.1").strip() or "127.0.0.1",
            port=_as_int(get("PORT", "8765"), 8765),
            db_path=get("DB", "") or str(PROJECT_ROOT / "data" / "radar.db"),
            mode=mode,
            llm_base=llm_base,
            llm_key=llm_key,
            llm_model=get("LLM_MODEL", "deepseek-chat").strip() or "deepseek-chat",
            llm_timeout=_as_float(get("LLM_TIMEOUT", "25"), 25.0),
            max_text_chars=max(100, _as_int(get("MAX_TEXT_CHARS", "2000"), 2000)),
            max_batch=max(1, min(100, _as_int(get("MAX_BATCH", "40"), 40))),
        )

