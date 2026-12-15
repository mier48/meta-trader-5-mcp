"""Local administration. No CLI command submits orders."""

import argparse
import json
import logging
import os
import sqlite3
import sys
import threading
import uuid
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Any

import uvicorn
from pydantic import TypeAdapter, ValidationError

from .bridge import Bridge
from .clock import Clocked
from .domain import Broker, Settings, Symbol, account, load, private
from .ftmo import report
from .http import http_app
from .indicators import calculate
from .oms import Engine, signed, utcnow
from .paper import Paper
from .reconcile import reconcile
from .risk import ledger
from .runtime import Runtime, directory
from .server import build
from .store import Store


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="mt5-mcp", description="Private MetaTrader 5 MCP and local controls"
    )
    p.add_argument("--home", type=Path, default=Path.home() / "Library/Application Support/mt5-mcp")
    p.add_argument("--config", type=Path, default=os.getenv("MT5_MCP_CONFIG"))
    entries = p.add_subparsers(dest="cmd", required=True)
    for name in ("install", "doctor", "status", "stop", "restart", "reconcile"):
        entries.add_parser(name)
    probe = entries.add_parser(
        "probe", help="read-only integration test, with no broker credentials or trades"
    )
    probe.add_argument("symbol")
    start = entries.add_parser("start")
    start.add_argument("--http-key", type=Path)
    start.add_argument("--port", type=int, default=8765)
    for group, options in {
        "config": ["validate"],
        "account": ["verify"],
        "risk": ["status"],
        "ftmo": ["status"],
        "audit": ["inspect"],
        "tools": ["list"],
        "kill-switch": ["activate", "reset"],
    }.items():
        sub = entries.add_parser(group)
        sub.add_argument("op", choices=options)
        if group == "audit":
            sub.add_argument("--limit", type=int, default=25)
        if group == "kill-switch":
            sub.add_argument("--acknowledge", action="store_true")
    for name in ("challenge", "approve"):
        sub = entries.add_parser(name)
        sub.add_argument("id")
        if name == "approve":
            sub.add_argument("signature")
    return p


def logs(root: Path, c: Settings) -> None:
    handler = RotatingFileHandler(root / "service.log", maxBytes=2_000_000, backupCount=3)
    handler.setFormatter(logging.Formatter('{"time":"%(asctime)s","event":%(message)s}'))
    logger = logging.getLogger("mt5")
    logger.propagate = False
    logger.handlers = [handler]
    logger.setLevel(c.log_level)


def run_server(args: argparse.Namespace, engine: Engine, bridge: Bridge) -> None:
    root = engine.store.root
    logs(root, engine.c)
    if args.http_key and engine.c.mode != "READ_ONLY":
        raise PermissionError("http_read_only")
    r = build(engine)
    signal = root / "control"

    def control() -> str:
        return signal.read_text() if signal.exists() else ""

    token = control()
    done = threading.Event()

    def monitor() -> None:
        nonlocal token
        while not done.wait(0.5):
            current = control()
            if token != current:
                token = current
                if current.startswith("stop"):
                    bridge.close()
                    os._exit(0)
                bridge.close()

    threading.Thread(target=monitor, daemon=True).start()
    try:
        if args.http_key:
            private(args.http_key)
            app = http_app(r, args.http_key.read_bytes().strip())
            uvicorn.run(
                app, host="127.0.0.1", port=args.port, access_log=False, proxy_headers=False
            )
        else:
            r.server.run()
    finally:
        done.set()


def execute(args: argparse.Namespace) -> Any:
    root = directory(args.home.expanduser().absolute())
    cmd = args.cmd
    if cmd in {"stop", "restart"}:
        tmp = root / uuid.uuid4().hex
        tmp.write_text(cmd + uuid.uuid4().hex)
        tmp.replace(root / "control")
        return {"requested": cmd, "scope": "all local sessions sharing this home"}
    runtime = Runtime(
        root / "windows",
        Path(os.environ.get("MT5_PREFIX", str(Runtime.prefix))).expanduser(),
        Path(os.environ.get("MT5_APP", str(Runtime.app))).expanduser(),
    )
    if cmd == "install":
        return {"runtime": str(runtime.install()), "checks": runtime.doctor()}
    if cmd == "doctor":
        return runtime.doctor()
    if cmd == "kill-switch" and args.op == "activate":
        try:
            Store.create(root / "HALT", b"halt")
        except FileExistsError:
            pass
    if cmd in {"kill-switch", "audit"}:
        db = Store(root)
        try:
            if cmd == "audit":
                with db.exclusive():
                    return {
                        "verified": True,
                        "events": db.verify()[-max(1, min(500, args.limit)) :],
                    }
            if args.op == "reset" and not args.acknowledge:
                raise ValueError("acknowledgement_required")
            db.switch(args.op == "activate")
            return {"halted": db.kill.exists()}
        finally:
            db.close()
    c = load(args.config)
    if cmd == "config":
        return {
            "valid": True,
            "mode": c.mode,
            "groups": [x for x in c.groups if x != "execution" or c.mode != "READ_ONLY"],
        }
    bridge = Bridge(runtime, c)
    store = Store(root)
    try:
        clocked = Clocked(bridge, c)
        source: Broker = Paper(clocked, c, store, utcnow) if c.mode == "PAPER_TRADING" else clocked
        e = Engine(source, c, store)
        if cmd == "probe":
            if c.mode != "READ_ONLY":
                raise ValueError("probe_read_only")
            symbol = TypeAdapter(Symbol).validate_python(args.symbol)
            if c.symbols and symbol not in c.symbols:
                raise PermissionError("symbol_denied")
            health = source.call("health")
            a = account(source, c)
            t = source.call("terminal_info")
            if not t["connected"]:
                raise ConnectionError("disconnected")
            tick = source.call("symbol_info_tick", symbol=symbol)
            bars = source.call("rates", symbol=symbol, frame="M5", count=100, offset=1)
            calculate(bars, 14)
            return dict(
                bridge=health,
                connected=True,
                account_detected=bool(a["login"]),
                ftmo_hint="ftmo" in (a["company"] + a["server"]).lower(),
                symbol=symbol,
                quote_age_seconds=round(utcnow().timestamp() - tick["time"], 2),
                server_clock=clocked.call("server_clock"),
                valid_quote=tick["ask"] >= tick["bid"] > 0,
                bars=len(bars),
                indicators=True,
                portfolio_read=isinstance(source.call("positions_get"), list)
                and isinstance(source.call("orders_get"), list),
            )
        if cmd == "tools":
            return build(e).names
        if cmd == "start":
            return run_server(args, e, bridge)
        if cmd == "challenge":
            with store.exclusive():
                row = e.get(store.verify(), args.id)
                if row["state"] != "AWAITING_APPROVAL":
                    raise ValueError("not_waiting")
                sys.stdout.buffer.write(signed(row))
                return None
        if cmd == "approve":
            return {"state": e.approve(args.id, args.signature)["state"]}
        if cmd == "reconcile":
            return reconcile(e)
        if cmd == "status":
            health = bridge.call("health")
            return {
                "mode": c.mode,
                "halted": store.kill.exists(),
                "bridge": health,
                "connected": bridge.call("terminal_info")["connected"],
                "server_clock": clocked.call("server_clock", probe=True),
            }
        if cmd == "account":
            a = account(source, c)
            return {
                "login": a["login"],
                "server": a["server"],
                "company": a["company"],
                "currency": a["currency"],
                "trade_mode": a["trade_mode"],
                "configured": bool(c.login),
            }
        s = e.current()
        if cmd == "risk":
            return {
                "halted": store.kill.exists(),
                "limits": c.limits.model_dump() if c.limits else None,
                "ledger": ledger(c, s) if c.initial else None,
                "equity": s.account["equity"],
            }
        return report(c, s)
    finally:
        bridge.close()
        store.close()


def main() -> None:
    os.umask(0o077)
    args = parser().parse_args()
    try:
        result = execute(args)
        if result is not None:
            print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))
    except (ValueError, OSError, sqlite3.Error) as err:
        code = type(err).__name__
        if isinstance(err, ValidationError):
            code += " " + ",".join(".".join(map(str, e["loc"])) for e in err.errors())
        elif (
            isinstance(err, (ValueError, OSError))
            and str(err).replace("_", "").replace("-", "").isalnum()
        ):
            code += " " + str(err)[:80]
        print(json.dumps({"error": code, "command": args.cmd}), file=sys.stderr)
        raise SystemExit(2) from None


if __name__ == "__main__":
    main()
