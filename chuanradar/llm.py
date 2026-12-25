"""Optional OpenAI-compatible LLM engine.

Works with DeepSeek, OpenAI and any local OpenAI-compatible server (Ollama,
vLLM, llama.cpp server, LM Studio...).  The heuristic engine remains the
fallback whenever this is not configured or the call fails.
"""

from __future__ import annotations

import json
import logging
import re
from typing import Any
from urllib.parse import urlsplit

from .heuristics import LABELS

logger = logging.getLogger("chuanradar.llm")


class LLMError(RuntimeError):
    pass


SYSTEM_PROMPT = """你是「串子雷达 ChuanRadar」的评论味觉分析器，混迹 B 站评论区多年，专治各种串、反串、硬广和 AI 水军。你的任务不是评判评论的立场对错，而是判断它的「表达味道」。

四个标签：
- chuan（串味/疑似反串）：反讽、反串、捧杀、高级黑、假装赞同实际贬低、抽象复读阴阳怪气。注意：直接的吐槽、正常的批评、普通的玩梗、真心的夸奖都不算串子；没有把握就不要打高分。
- ai（AI 水军）：模板化结构（首先/其次/综上/值得注意的是）、客服腔收尾（希望对你有帮助）、空泛套话、过度均衡工整、毫无个人语气。有真实细节和活人味的长评论不算。
- ad（硬广）：联系方式、私信/主页引流、卖课卖资料、兼职副业、返利、链接、带货软广。
- sincere（真情实感）：其余正常表达，包括普通的提问、赞美、吐槽、分享和玩梗。大多数评论都属于这一类。

评分是 0-100 的「味觉浓度」：chuan/ai/ad 表示该嫌疑有多强；sincere 表示有多像正常活人。四个分数都要给整数，不要因为评论很短或很长就自动判某一类。

理由 reason 要求：只写一句话，不超过 36 个汉字，像评论区老哥的锐评，有一点幽默，但不造谣、不辱骂、不人身攻击、不评价立场；必须扣住评论里具体的措辞或句式（如"首先其次"、"不会真有人……吧"、"私信领取"），不要空喊"这是串子"。

只输出一个 JSON 对象，不要 markdown 代码块，不要额外文字：
{"label":"chuan|ai|ad|sincere","scores":{"chuan":0,"ai":0,"ad":0,"sincere":0},"reason":"……"}"""


def build_messages(text: str) -> list[dict[str, str]]:
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": "评论原文：\n" + text},
    ]


def _clamp_score(value: Any) -> int:
    try:
        return max(0, min(100, int(round(float(value)))))
    except (TypeError, ValueError):
        return 0


def parse_llm_content(content: str) -> dict[str, Any] | None:
    """Extract the first JSON object from model output; tolerate code fences."""
    if not isinstance(content, str):
        return None
    raw = content.strip()
    if raw.startswith("```"):
        raw = re.sub(r"^```[a-zA-Z]*\s*", "", raw)
        raw = re.sub(r"\s*```$", "", raw)
    if not raw.startswith("{"):
        start = raw.find("{")
        end = raw.rfind("}")
        if start < 0 or end <= start:
            return None
        raw = raw[start : end + 1]
    try:
        obj = json.loads(raw)
    except (TypeError, ValueError):
        return None
    return obj if isinstance(obj, dict) else None


def normalize_llm_result(obj: dict[str, Any]) -> dict[str, Any] | None:
    if not isinstance(obj, dict):
        return None
    raw_scores = obj.get("scores")
    if not isinstance(raw_scores, dict):
        return None
    alias = {
        "chuan": "chuan",
        "串味": "chuan",
        "反串": "chuan",
        "ai": "ai",
        "AI 水军": "ai",
        "ai水军": "ai",
        "ad": "ad",
        "硬广": "ad",
        "sincere": "sincere",
        "真情实感": "sincere",
    }
    scores: dict[str, int] = {k: 0 for k in LABELS}
    for key, val in raw_scores.items():
        mapped = alias.get(str(key).strip())
        if mapped:
            scores[mapped] = _clamp_score(val)

    label_raw = str(obj.get("label", "")).strip()
    label = alias.get(label_raw) or alias.get(label_raw.lower())
    if label not in LABELS:
        label = max(scores, key=lambda k: scores[k])
    if all(v == 0 for v in scores.values()):
        scores[label] = 60

    reason = obj.get("reason")
    if not isinstance(reason, str) or not reason.strip():
        reason = "雷达扫了一圈，先说结论，理由欠奉。"
    reason = re.sub(r"\s+", " ", reason).strip()
    if len(reason) > 80:
        reason = reason[:79].rstrip() + "…"
    return {
        "label": label,
        "label_name": LABELS[label],
        "score": int(scores[label]),
        "scores": scores,
        "reason": reason,
        "hits": [],
    }


class LLMEngine:
    def __init__(
        self,
        base_url: str,
        api_key: str,
        model: str,
        timeout: float = 25.0,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.model = model
        self.timeout = timeout
        self.signature = f"llm:{model}:v1"

    def _post(self, payload: dict[str, Any]) -> Any:
        try:
            import requests
        except ImportError as exc:  # pragma: no cover - dependency is declared
            raise LLMError("requests is not installed") from exc

        url = self.base_url + "/chat/completions"
        target = urlsplit(url)
        local_http = target.scheme == "http" and target.hostname in {"127.0.0.1", "localhost", "::1"}
        if not target.hostname or target.username is not None or target.query or target.fragment:
            raise LLMError("invalid model service URL")
        if target.scheme != "https" and not local_http:
            raise LLMError("remote model services require HTTPS")
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        try:
            resp = requests.post(
                url,
                headers=headers,
                json=payload,
                timeout=(5, self.timeout),
                allow_redirects=False,
            )
        except requests.RequestException as exc:
            raise LLMError(f"request failed: {type(exc).__name__}") from exc
        if resp.status_code >= 300:
            raise LLMError(f"HTTP {resp.status_code}")
        try:
            return resp.json()
        except ValueError as exc:
            raise LLMError("response is not JSON") from exc

    def analyze(self, text: str) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": build_messages(text),
            "temperature": 0.2,
            "max_tokens": 220,
            "stream": False,
            "response_format": {"type": "json_object"},
        }
        try:
            data = self._post(payload)
        except LLMError as exc:
            # Some OpenAI-compatible servers reject response_format; retry plain.
            if "HTTP 400" not in str(exc) and "HTTP 422" not in str(exc):
                raise
            payload.pop("response_format", None)
            data = self._post(payload)

        try:
            content = data["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise LLMError("unexpected completion shape") from exc
        obj = parse_llm_content(content)
        if obj is None:
            raise LLMError("model did not return JSON")
        result = normalize_llm_result(obj)
        if result is None:
            raise LLMError("model JSON has no scores")
        result["engine"] = f"llm:{self.model}"
        return result

