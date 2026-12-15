"""Broker server clock. MT5 stamps ticks, bars, deals and orders with the trade server's wall
clock written as if it were UTC. Above this wrapper every epoch is real UTC."""

import threading
import time
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any
from zoneinfo import ZoneInfo

from .domain import Broker, Row, Settings
from .worker import fingerprint

STEP = 1800  # broker offsets are whole half hours
LEAD = 5  # a quote may lead local UTC only by clock jitter
FRESH = 120  # an older quote proves nothing about the offset
PAIR = 600  # two probes further apart do not show a live feed
RETRY = 5  # seconds between detection attempts while unknown
REFRESH = 300  # seconds between cross-check probes
DST = {"us": ZoneInfo("America/New_York"), "eu": ZoneInfo("Europe/London")}
SECONDS = {
    "time",
    "time_setup",
    "time_done",
    "time_expiration",
    "time_update",
    "start_time",
    "expiration_time",
}
MILLIS = {"time_msc", "time_setup_msc", "time_done_msc", "time_update_msc"}
OUTPUT = {
    "symbol_info",
    "symbol_info_tick",
    "rates",
    "ticks",
    "positions_get",
    "orders_get",
    "history_orders_get",
    "history_deals_get",
    "server_time",
}


def iso(t: float | None) -> str | None:
    return None if t is None else datetime.fromtimestamp(t, UTC).isoformat()


class ServerClock:
    """Offset = server wall clock minus UTC, in seconds. Configured rule or detected."""

    def __init__(self, c: Settings):
        self.fixed = c.server_offset
        self.dst = c.server_dst
        self.allowed = frozenset(c.server_offsets)
        self.detected: int | None = None
        self.confirmed: float | None = None
        self.conflict: int | None = None
        self.pending: tuple[int, float, float] | None = None
        self.last: Row | None = None
        self.changes = 0

    def offset(self, utc: float) -> int | None:
        if self.fixed is None:
            return self.detected
        if self.dst and datetime.fromtimestamp(utc, DST[self.dst]).dst():
            return self.fixed + 3600
        return self.fixed

    def state(self, now: float) -> str:
        if self.conflict is not None:
            return "conflict"
        return "unknown" if self.offset(now) is None else "ok"

    def to_server(self, utc: float) -> int:
        o = self.offset(utc)
        if o is None or self.conflict is not None:
            raise ValueError("server_clock_" + ("conflict" if o is not None else "unknown"))
        return int(utc + o)

    def to_utc(self, server: float) -> float:
        if self.fixed is None or not self.dst:
            o = self.offset(server)
            if o is None or self.conflict is not None:
                raise ValueError("server_clock_" + ("conflict" if o is not None else "unknown"))
            return server - o
        if self.conflict is not None:
            raise ValueError("server_clock_conflict")
        for o in (self.fixed + 3600, self.fixed):
            if self.offset(server - o) == o:
                return server - o
        return server - self.fixed  # nonexistent wall time at the spring transition

    def observe(self, server: float, now: float) -> str:
        """Feed the freshest server quote. Changes need two live, agreeing probes."""
        raw = server - now
        cand = STEP * round(raw / STEP)
        age = cand - raw
        result = "stale" if not -LEAD <= age <= FRESH else "not_allowed"
        if result == "not_allowed" and cand in self.allowed:
            expected = self.offset(now)
            prev, self.pending = self.pending, (cand, server, now)
            if cand == expected:
                self.confirmed, self.conflict, self.pending = now, None, None
                result = "confirmed"
            elif prev and prev[0] == cand and server > prev[1] and 0 < now - prev[2] <= PAIR:
                self.pending = None
                if self.fixed is not None:
                    self.conflict = cand
                    result = "conflict"
                else:
                    self.detected, self.confirmed = cand, now
                    self.changes += 1
                    result = "detected"
            else:
                result = "pending"
        self.last = dict(
            at_utc=iso(now),
            offset_seconds=cand,
            quote_age_seconds=round(age, 3),
            result=result,
        )
        return result

    def status(self, now: float) -> Row:
        state = self.state(now)
        return dict(
            status=state,
            ready=state == "ok",
            time_basis="utc",
            source="configured" if self.fixed is not None else "detected",
            offset_seconds=self.offset(now),
            dst=self.dst,
            allowed_offsets=sorted(self.allowed),
            confirmed_utc=iso(self.confirmed),
            conflict_offset=self.conflict,
            last_probe=self.last,
            changes=self.changes,
        )


class Clocked:
    """Broker wrapper: UTC windows go to MT5 in server time, MT5 times come back in UTC."""

    def __init__(
        self,
        inner: Broker,
        c: Settings,
        now: Callable[[], float] = time.time,
        sleep: Callable[[float], None] = time.sleep,
    ):
        self.inner, self.clock, self.now, self.sleep = inner, ServerClock(c), now, sleep
        self.lock = threading.RLock()
        self.probed = self.attempted = float("-inf")
        self.error: str | None = None

    def __getattr__(self, name: str) -> Any:
        return getattr(self.inner, name)

    def probe(self) -> None:
        self.attempted = self.now()
        try:
            for attempt in range(4):
                if attempt:
                    self.sleep(0.5)
                latest = self.inner.call("server_time")["time_msc"] / 1000
                if self.clock.observe(latest, self.now()) != "pending":
                    break
            self.probed, self.error = self.now(), None
        except Exception as exc:
            self.error = type(exc).__name__

    def ensure(self, force: bool = False) -> float:
        with self.lock:
            now = self.now()
            known = self.clock.state(now) != "unknown"
            if force or now - (self.probed if known else self.attempted) >= (
                REFRESH if known else RETRY
            ):
                self.probe()
            return self.now()

    def ready(self) -> int:
        now = self.ensure()
        offset = self.clock.offset(now)
        if self.clock.state(now) != "ok" or offset is None:
            raise ValueError("server_clock_" + self.clock.state(now))
        return offset

    def utc(self, data: Any) -> Any:
        if isinstance(data, list):
            return [self.utc(x) for x in data]
        if not isinstance(data, dict):
            return data
        out = dict(data)
        for k, v in data.items():
            if v and k in SECONDS:
                out[k] = round(self.clock.to_utc(v))
            elif v and k in MILLIS:
                out[k] = v - 1000 * round(v / 1000 - self.clock.to_utc(v / 1000))
        return out

    def request(self, req: Row) -> Row:
        if req.get("expiration"):
            return {**req, "expiration": self.clock.to_server(req["expiration"])}
        return req

    def call(self, method: str, **p: Any) -> Any:
        if method == "server_clock":
            with self.lock:
                now = self.ensure(force=bool(p.get("probe")))
                return {**self.clock.status(now), "probe_error": self.error}
        if method in OUTPUT or "start" in p or "end" in p or method == "order_check":
            self.ready()
            for k in ("start", "end"):
                if k in p:
                    p[k] = self.clock.to_server(p[k])
            if method == "order_check":
                p["request"] = self.request(p["request"])
        data = self.inner.call(method, **p)
        if method == "server_time":
            with self.lock:
                self.clock.observe(data["time_msc"] / 1000, self.now())
        return self.utc(data) if method in OUTPUT else data

    def submit(self, **p: Any) -> Any:
        offset = self.ready()
        raw = self.inner.call("positions_get") + self.inner.call("orders_get")
        if fingerprint(self.utc(raw)) == p.get("book"):
            p["book"] = fingerprint(raw)
        p["request"] = self.request(p["request"])
        return self.inner.submit(**p, clock_offset=offset)
