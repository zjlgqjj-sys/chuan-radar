"""CLI entry point: ``python -m chuanradar`` / ``chuanradar``."""

from __future__ import annotations

import argparse
import logging
import sys

from . import __version__
from .app import create_app
from .config import Config


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="chuanradar",
        description="串子雷达 ChuanRadar — 只有串子才懂串子。本地评论味觉雷达。",
    )
    parser.add_argument("--host", default=None, help="监听地址（默认 127.0.0.1）")
    parser.add_argument("--port", type=int, default=None, help="监听端口（默认 8765）")
    parser.add_argument("--mode", choices=["auto", "heuristic", "llm"], default=None, help="分析引擎模式")
    parser.add_argument("--heuristic", action="store_true", help="强制离线启发式引擎（不调用 LLM）")
    parser.add_argument("--version", action="version", version=f"chuan-radar {__version__}")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    cfg = Config.from_env()
    if args.host:
        cfg.host = args.host
    if args.port:
        cfg.port = args.port
    if args.mode:
        cfg.mode = args.mode
    if args.heuristic:
        cfg.mode = "heuristic"

    app = create_app(cfg)
    desc = app.extensions["radar"]["engine"].describe()
    active = desc["active"]
    print("")
    print("  🥷 串子雷达 ChuanRadar v" + __version__)
    print(f"  ├ 演示页: http://{cfg.host}:{cfg.port}/demo")
    print(f"  ├ 健康检查: http://{cfg.host}:{cfg.port}/health")
    print(f"  └ 分析引擎: {active}" + (f" ({desc['model']})" if desc.get("model") else "（离线启发式）"))
    print("")
    try:
        app.run(host=cfg.host, port=cfg.port, debug=False, use_reloader=False, threaded=True)
    except KeyboardInterrupt:
        print("\n雷达下班。")
    return 0


if __name__ == "__main__":
    sys.exit(main())

