"""CLI entry point: ``python -m mihomo_pilot``."""

from __future__ import annotations

import argparse
import json
import logging
import sys
from dataclasses import replace

from .config import ConfigError, load_config
from .engine import Engine


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="mihomo-pilot",
        description="监控 mihomo 节点质量，把托管组切换到实测更快的节点",
    )
    parser.add_argument("-c", "--config", help="配置文件路径（也可用 MIHOMO_PILOT_CONFIG）")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true", help="只记录决策，不发出写请求")
    mode.add_argument("--live", action="store_true", help="允许真实切换（需配置与授权都允许）")
    parser.add_argument("--once", action="store_true", help="只跑一轮，打印 JSON 后退出")
    parser.add_argument("--check", action="store_true", help="只校验配置并连通控制器，然后退出")
    parser.add_argument("--host", help="覆盖 server.host")
    parser.add_argument("--port", type=int, help="覆盖 server.port")
    parser.add_argument("--log-level", help="覆盖 log_level")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        cfg = load_config(args.config)
    except ConfigError as exc:
        print(f"配置错误: {exc}", file=sys.stderr)
        return 2

    if args.dry_run:
        cfg = replace(cfg, dry_run=True)
    if args.live:
        cfg = replace(cfg, dry_run=False)
    if args.host:
        cfg = replace(cfg, server=replace(cfg.server, host=args.host))
    if args.port:
        cfg = replace(cfg, server=replace(cfg.server, port=args.port))
    if args.log_level:
        cfg = replace(cfg, log_level=args.log_level.upper())

    logging.basicConfig(
        level=getattr(logging, cfg.log_level, logging.INFO),
        format="%(asctime)s %(levelname)-7s %(name)s: %(message)s",
    )
    log = logging.getLogger("mihomo_pilot")
    log.info(
        "启动: controller=%s groups=%s dry_run=%s interval=%ss probe=%s",
        cfg.controller.url,
        ",".join(cfg.groups),
        cfg.dry_run,
        cfg.interval_s,
        cfg.probe.url,
    )

    engine = Engine(cfg)

    if args.check:
        round_ = engine.run_once()
        payload = round_.to_dict()
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 0 if round_.controller_ok else 1

    if args.once:
        round_ = engine.run_once()
        print(json.dumps(round_.to_dict(), ensure_ascii=False, indent=2))
        return 0 if round_.controller_ok else 1

    import uvicorn

    from .web import create_app

    engine.start()
    try:
        uvicorn.run(
            create_app(engine),
            host=cfg.server.host,
            port=cfg.server.port,
            log_level=cfg.log_level.lower(),
            access_log=False,
        )
    finally:
        engine.stop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
