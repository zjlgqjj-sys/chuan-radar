"""Flask application exposing the local radar API and demo page."""

from __future__ import annotations

import copy
import logging
from pathlib import Path
from typing import Any

from flask import Flask, Response, jsonify, redirect, request

from . import __version__
from .config import Config
from .engine import RadarEngine, cache_key, text_hash
from .heuristics import LABELS
from .store import Store

logger = logging.getLogger("chuanradar.app")


def create_app(config: Config | None = None) -> Flask:
    cfg = config or Config.from_env()
    app = Flask(__name__, static_folder=None)
    app.json.ensure_ascii = False
    store = Store(cfg.db_path)
    engine = RadarEngine(cfg)
    app.extensions["radar"] = {"config": cfg, "store": store, "engine": engine}

    @app.after_request
    def _cors(resp: Response) -> Response:
        # The service listens on 127.0.0.1 only.  Only browser-extension origins
        # get CORS headers; arbitrary websites must not be able to read local
        # feedback/stats or spend an LLM key by talking to this port.  The demo
        # page is served same-origin and needs no CORS at all.
        origin = request.headers.get("Origin", "")
        if origin.startswith(("chrome-extension://", "moz-extension://")):
            resp.headers["Access-Control-Allow-Origin"] = origin
            resp.headers["Vary"] = "Origin"
            resp.headers["Access-Control-Allow-Headers"] = "Content-Type"
            resp.headers["Access-Control-Allow-Methods"] = "GET, POST, OPTIONS"
        return resp

    def _error(message: str, code: str, status: int):
        return jsonify({"ok": False, "error": message, "code": code}), status

    @app.get("/health")
    def health():
        return jsonify(
            {
                "ok": True,
                "name": "chuan-radar",
                "version": __version__,
                "engine": engine.describe(),
                "labels": LABELS,
            }
        )

    @app.get("/stats")
    def stats():
        return jsonify({"ok": True, "version": __version__, **store.stats()})

    @app.post("/analyze")
    def analyze():
        payload = request.get_json(silent=True)
        if not isinstance(payload, dict):
            return _error("请求体必须是 JSON 对象", "bad_request", 400)
        items = payload.get("items")
        if not isinstance(items, list) or not items:
            return _error("items 必须是非空数组", "bad_request", 400)
        if len(items) > cfg.max_batch:
            return _error(f"一次最多分析 {cfg.max_batch} 条评论", "too_many_items", 413)

        results: list[dict[str, Any]] = []
        cached = 0
        for idx, item in enumerate(items):
            if not isinstance(item, dict):
                return _error(f"items[{idx}] 必须是对象", "bad_request", 400)
            raw_text = item.get("text")
            if not isinstance(raw_text, str):
                return _error(f"items[{idx}].text 必须是字符串", "bad_request", 400)
            text = raw_text.strip()
            if not text:
                return _error(f"items[{idx}].text 不能为空", "bad_request", 400)
            if len(text) > cfg.max_text_chars:
                text = text[: cfg.max_text_chars]

            item_id = item.get("id", str(idx))
            digest = text_hash(text)
            key = cache_key(text, engine.signature)
            cached_result = store.get_cache(key)
            if cached_result is not None:
                result = copy.deepcopy(cached_result)
                cached += 1
            else:
                result = engine.analyze(text)
                # Don't cache a heuristic fallback under the LLM cache key:
                # the provider may be temporarily down and should be retried.
                if "(fallback)" not in str(result.get("engine", "")):
                    store.put_cache(key, result, str(result.get("engine", "unknown")))

            result["id"] = item_id
            result["text_hash"] = digest
            results.append(result)

        return jsonify(
            {
                "ok": True,
                "count": len(results),
                "cached": cached,
                "engine": engine.describe(),
                "results": results,
            }
        )

    @app.post("/feedback")
    def feedback():
        payload = request.get_json(silent=True)
        if not isinstance(payload, dict):
            return _error("请求体必须是 JSON 对象", "bad_request", 400)
        verdict = str(payload.get("verdict", "")).strip().lower()
        if verdict not in ("up", "down"):
            return _error("verdict 只能是 up 或 down", "bad_request", 400)
        label = str(payload.get("label", "")).strip()
        if label not in LABELS:
            return _error("label 不合法", "bad_request", 400)
        comment_hash = str(payload.get("comment_hash", "")).strip()
        if not comment_hash or len(comment_hash) > 64:
            return _error("comment_hash 不合法", "bad_request", 400)
        try:
            score = int(payload.get("score", 0))
        except (TypeError, ValueError):
            return _error("score 必须是整数", "bad_request", 400)
        score = max(0, min(100, score))
        engine_name = str(payload.get("engine", ""))[:64] or "unknown"
        try:
            row_id = store.add_feedback(comment_hash, label, score, verdict, engine_name)
        except Exception as exc:  # noqa: BLE001
            logger.exception("failed to store feedback")
            return _error(f"记录反馈失败: {type(exc).__name__}", "server_error", 500)
        return jsonify({"ok": True, "id": row_id, "stats": store.stats()})

    @app.get("/export/feedback")
    def export_feedback():
        limit = request.args.get("limit", default=5000, type=int)
        limit = max(1, min(limit or 5000, 20000))
        return jsonify({"ok": True, "items": store.export_feedback(limit)})

    demo_path = Path(__file__).resolve().parent / "demo.html"

    @app.get("/")
    def index():
        return redirect("/demo")

    @app.get("/demo")
    def demo():
        try:
            html = demo_path.read_text(encoding="utf-8")
        except OSError:
            return _error("demo 页面缺失", "not_found", 404)
        return Response(html, mimetype="text/html; charset=utf-8")

    @app.get("/favicon.ico")
    def favicon():
        return Response(status=204)

    return app
