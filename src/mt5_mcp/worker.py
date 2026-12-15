"""Self-contained Windows adapter. Only Python 3.12 stdlib until main()."""

import hashlib
import hmac
import importlib
import json
import math
import sys
import time
from datetime import UTC, datetime
from typing import Any

MAX_FRAME = 4 * 1024 * 1024
FRAMES = "M1 M2 M3 M4 M5 M6 M10 M12 M15 M20 M30 H1 H2 H3 H4 H6 H8 H12 D1 W1 MN1".split()
READ = {
    "account_info",
    "terminal_info",
    "positions_get",
    "orders_get",
    "symbols_get",
    "symbol_info",
    "symbol_info_tick",
    "history_deals_get",
    "history_orders_get",
    "order_calc_profit",
    "order_calc_margin",
    "order_check",
    "rates",
    "ticks",
    "server_time",
}


def encode(obj: Any) -> bytes:
    return json.dumps(obj, sort_keys=True, allow_nan=False, separators=(",", ":")).encode("ascii")


def sign(key: bytes, seq: int, kind: str, obj: Any) -> bytes:
    data = encode([seq, kind, obj])
    frame = hmac.digest(key, data, "sha256").hex().encode() + b" " + data + b"\n"
    if len(frame) > MAX_FRAME:
        raise ValueError("frame_size")
    return frame


def verify(key: bytes, seq: int, kind: str, frame: bytes) -> Any:
    if len(frame) > MAX_FRAME or not frame.endswith(b"\n"):
        raise ValueError("frame_invalid")
    tag, body = frame[:-1].split(b" ", 1)
    if not hmac.compare_digest(tag, hmac.digest(key, body, "sha256").hex().encode()):
        raise ValueError("bad_mac")
    n, k, payload = json.loads(body)
    if n != seq or k != kind:
        raise ValueError("replay")
    return payload


def convert(v: Any) -> Any:
    if hasattr(v, "_asdict"):
        return {
            k: convert(x)
            for k, x in v._asdict().items()
            if k
            not in {"name_address", "path", "data_path", "commondata_path", "email", "external_id"}
        }
    if hasattr(v, "dtype") and v.dtype.names:
        return [{k: r[k].item() for k in v.dtype.names} for r in v]
    if isinstance(v, (tuple, list)):
        return [convert(x) for x in v]
    return v


def utc(t: int) -> datetime:
    return datetime.fromtimestamp(t, UTC)


def fingerprint(rows: list[dict[str, Any]]) -> str:
    keys = (
        "ticket",
        "symbol",
        "type",
        "volume",
        "volume_current",
        "price_open",
        "price_stoplimit",
        "sl",
        "tp",
        "time_expiration",
        "identifier",
    )
    return hashlib.sha256(
        encode(
            [
                {k: r.get(k) for k in keys}
                for r in sorted(rows, key=lambda i: (i["ticket"], i["symbol"]))
            ]
        )
    ).hexdigest()


class Gateway:
    def __init__(self, mt: Any, boot: dict[str, Any]):
        self.mt = mt
        self.boot = boot
        self.identity = boot.get("account")
        self.used: set[str] = set()
        self.checked: bytes | None = None

    def account(self) -> Any:
        a = self.mt.account_info()
        if a is None:
            raise ConnectionError("account_unavailable")
        identity = [a.login, a.server]
        if self.identity is None:
            self.identity = identity
        if self.identity != identity:
            raise PermissionError("account_changed")
        return a

    def execute(self, p: dict[str, Any]) -> Any:
        if not self.boot.get("enabled") or not self.boot.get("account"):
            raise PermissionError("disabled")
        offset = p.get("clock_offset")
        if type(offset) is not int or offset % 1800 or not -43200 <= offset <= 50400:
            raise ValueError("clock_offset")
        a = self.account()
        req = p["request"]
        s = req["symbol"]
        if (
            a.trade_mode != self.mt.ACCOUNT_TRADE_MODE_DEMO
            or s not in self.boot["symbols"]
            or p["id"] in self.used
        ):
            raise PermissionError("unauthorized")
        if not a.trade_allowed or not a.trade_expert or not self.mt.terminal_info().trade_allowed:
            raise PermissionError("trading_disabled")
        if self.checked != encode(req):
            raise PermissionError("missing_preflight")
        self.checked = None
        pos = convert(self.mt.positions_get())
        orders = convert(self.mt.orders_get())
        if fingerprint(pos + orders) != p["book"]:
            raise ValueError("portfolio_changed")
        if req.get("position") and req["action"] == self.mt.TRADE_ACTION_DEAL:
            target = next(
                (x for x in pos if x["ticket"] == req["position"] and x["symbol"] == s), None
            )
            if (
                not target
                or target["type"] == req["type"]
                or not 0 < req["volume"] <= target["volume"]
            ):
                raise ValueError("invalid_reduction")
        if req["action"] != self.mt.TRADE_ACTION_REMOVE:
            tick = self.mt.symbol_info_tick(s)
            price = tick.ask if p["buy"] else tick.bid
            if (
                not (
                    math.isfinite(tick.ask) and math.isfinite(tick.bid) and tick.ask >= tick.bid > 0
                )
                or not 0 <= time.time() + offset - tick.time <= p["age"]
                or abs(price - p["quote"]) > p["tolerance"]
                or tick.ask - tick.bid > p["spread"]
            ):
                raise ValueError("quote_changed")
        current = self.account()
        if (
            current.trade_mode != self.mt.ACCOUNT_TRADE_MODE_DEMO
            or not math.isfinite(current.equity)
            or not math.isfinite(current.margin_free)
            or current.balance != p["balance"]
            or current.equity < p["min_equity"]
            or current.margin_free < p["min_free"]
            or time.time() > p["deadline"]
        ):
            raise ValueError("snapshot_changed")
        self.used.add(p["id"])
        return self.mt.order_send(req)

    def call(self, m: str, p: dict[str, Any]) -> Any:
        if m == "health":
            return {"mt5": self.mt.__version__, "python": sys.version.split()[0]}
        if m == "commit":
            return self.execute(p)
        if m not in READ:
            raise ValueError("unknown_method")
        if m == "terminal_info":
            return self.mt.terminal_info()
        account = self.account()
        if m == "account_info":
            info = convert(account)
            info.pop("name", None)
            return info
        if m == "rates":
            if p["frame"] not in FRAMES:
                raise ValueError("timeframe")
            tf = getattr(self.mt, "TIMEFRAME_" + p["frame"])
            if "end" in p:
                return self.mt.copy_rates_from(p["symbol"], tf, utc(p["end"]), p["count"])
            return self.mt.copy_rates_from_pos(p["symbol"], tf, p["offset"], p["count"])
        if m == "ticks":
            return self.mt.copy_ticks_from(
                p["symbol"], utc(p["start"]), p["count"], self.mt.COPY_TICKS_ALL
            )
        if m.startswith("history_"):
            return getattr(self.mt, m)(utc(p["start"]), utc(p["end"]))
        if m == "server_time":
            latest = count = 0
            for item in self.mt.symbols_get() or ():
                tick = self.mt.symbol_info_tick(item.name) if getattr(item, "select", 0) else None
                if tick is not None:
                    count += 1
                    latest = max(latest, getattr(tick, "time_msc", 0) or tick.time * 1000)
            return {"time_msc": latest, "symbols": count}
        if m == "symbols_get":
            symbols = self.mt.symbols_get()
            if symbols is None:
                return None
            return [x.name for x in symbols]
        if m in {"symbol_info", "symbol_info_tick"}:
            return getattr(self.mt, m)(p["symbol"])
        if m == "order_check":
            self.checked = None
            result = self.mt.order_check(p["request"])
            if self.boot.get("enabled") and result is not None and result.retcode == 0:
                self.checked = encode(p["request"])
            return result
        if m.startswith("order_calc_"):
            args = [p["side"], p["symbol"], p["volume"], p["price"]]
            if m == "order_calc_profit":
                args.append(p["exit"])
            return getattr(self.mt, m)(*args)
        return getattr(self.mt, m)()


def main() -> None:
    stream = sys.stdin.buffer
    boot = json.loads(stream.readline(8192))
    key = bytes.fromhex(boot.pop("key"))
    mt = importlib.import_module("MetaTrader5")
    gateway = Gateway(mt, boot)
    connected = False
    seq = 0
    try:
        while frame := stream.readline(MAX_FRAME + 1):
            seq += 1
            method, params = verify(key, seq, "request", frame)
            try:
                if not connected and method != "health":
                    connected = mt.initialize(
                        r"C:\Program Files\MetaTrader 5\terminal64.exe", timeout=10000
                    )
                    if not connected:
                        raise ConnectionError("initialize")
                result = gateway.call(method, params)
                if result is None:
                    raise ConnectionError("empty")
                reply = sign(key, seq, "response", {"data": convert(result)})
            except ConnectionError:
                reply = sign(key, seq, "response", {"error": "ipc", "code": mt.last_error()[0]})
            except (PermissionError, ValueError) as err:
                reply = sign(key, seq, "response", {"error": str(err)[:64]})
            except Exception:
                reply = sign(key, seq, "response", {"error": "adapter_failure"})
            sys.stdout.buffer.write(reply)
            sys.stdout.buffer.flush()
    finally:
        if connected:
            mt.shutdown()


if __name__ == "__main__":
    main()
