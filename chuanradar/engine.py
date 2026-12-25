"""Engine selection, optional LLM fallback and public analysis facade."""

from __future__ import annotations

import hashlib
import logging
from typing import Any

from .config import Config
from .heuristics import LABELS, THRESHOLDS, HeuristicEngine
from .llm import LLMEngine

logger = logging.getLogger("chuanradar.engine")


def text_hash(text: str) -> str:
    compact = " ".join(text.split())
    return hashlib.sha256(compact.encode("utf-8")).hexdigest()[:16]


def cache_key(text: str, signature: str) -> str:
    compact = " ".join(text.split())
    return hashlib.sha256((signature + "\x1f" + compact).encode("utf-8")).hexdigest()


class RadarEngine:
    def __init__(self, config: Config) -> None:
        self.config = config
        self.heuristic = HeuristicEngine()
        self.llm: LLMEngine | None = None
        self.fallback_reason: str | None = None
        if config.mode in ("auto", "llm"):
            if config.llm_key and config.llm_model:
                self.llm = LLMEngine(
                    base_url=config.llm_base,
                    api_key=config.llm_key,
                    model=config.llm_model,
                    timeout=config.llm_timeout,
                )
            elif config.mode == "llm":
                self.fallback_reason = "missing_api_key"
                logger.warning("LLM mode requested but no API key was configured; using heuristics")

    @property
    def signature(self) -> str:
        if self.llm is None:
            return self.heuristic.signature
        return getattr(self.llm, "signature", f"llm:{self.config.llm_model}:v1")

    def describe(self) -> dict[str, Any]:
        return {
            "requested_mode": self.config.mode,
            "active": "llm" if self.llm is not None else "heuristic",
            "model": self.llm.model if self.llm is not None else None,
            "fallback_reason": self.fallback_reason,
            "thresholds": dict(THRESHOLDS),
        }

    def analyze(self, text: str) -> dict[str, Any]:
        text = text.strip()
        if self.llm is not None:
            try:
                return self.llm.analyze(text)
            except Exception as exc:  # noqa: BLE001 - any provider failure falls back
                logger.warning("LLM analysis failed (%s); falling back to heuristics", type(exc).__name__)
                result = self.heuristic.analyze(text)
                result["engine"] = "heuristic(fallback)"
                result["fallback"] = type(exc).__name__
                return result
        return self.heuristic.analyze(text)


__all__ = ["RadarEngine", "cache_key", "text_hash", "LABELS"]
