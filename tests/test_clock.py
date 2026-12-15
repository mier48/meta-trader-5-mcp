"""MT5 stamps everything in broker server time. Offsets 0, +2 h and +3 h must all yield UTC."""

import asyncio
import time
from datetime import UTC, datetime

import pytest
from conftest import NOW, Sim
from pydantic import ValidationError

from mt5_mcp.api import Registry
from mt5_mcp.clock import Clocked, ServerClock
from mt5_mcp.domain import Settings
from mt5_mcp.market import market
from mt5_mcp.oms import Engine, snapshot
from mt5_mcp.orders import quote
from mt5_mcp.risk import ledger
from mt5_mcp.store import Store
from mt5_mcp.worker import fingerprint

OFFSETS = [0, 7200, 10800]
T = int(NOW.timestamp())


class ServerSim(Sim):
    """Sim whose MT5 clock runs `offset` seconds ahead of UTC, windows included."""

    def __init__(self, offset, now=lambda: float(T)):
        super().__init__()
        self.offset, self.now = offset, now

    def call(self, method, **p):
        o = self.offset
        if method == "server_time":
            return {"time_msc": int((self.now() - 1 + o) * 1000), "symbols": 3}
        if method == "symbol_info_tick":
            return {**self.tick, "time": self.tick["time"] + o}
        if method in ("history_deals_get", "positions_get", "orders_get"):
            rows = {"history_deals_get": self.deals, "positions_get": self.pos}.get(
                method, self.orders
            )
            out = [
                {k: v + o if k in ("time", "time_expiration") and v else v for k, v in r.items()}
                for r in rows
            ]
            if method.startswith("history"):
                out = [r for r in out if p["start"] <= r["time"] <= p["end"]]
            return out
        return super().call(method, **p)


class Ticking:
    def __init__(self, start=float(T)):
        self.t = start

    def __call__(self):
        return self.t

    def sleep(self, seconds):
        self.t += seconds


def clocked(sim, cfg, offset, configured=True, now=None):
    c = cfg.model_copy(update={"server_offset": offset if configured else None})
    clock = now or Ticking()
    return Clocked(sim, c, now=clock, sleep=getattr(clock, "sleep", lambda s: None))


@pytest.mark.parametrize("configured", [True, False])
@pytest.mark.parametrize("offset", OFFSETS)
def test_fresh_quote_accepted(offset, configured, cfg, snap):
    clock = Ticking()
    sim = ServerSim(offset, clock)
    sim.tick["time"] = T - 2
    b = clocked(sim, cfg, offset, configured, clock)
    _, tick = quote(b, cfg, snap, "X")
    assert tick["time"] == T - 2
    status = b.call("server_clock")
    assert status["ready"] and status["offset_seconds"] == offset
    assert status["source"] == ("configured" if configured else "detected")
    if offset:
        with pytest.raises(ValueError, match="stale_quote"):
            quote(sim, cfg, snap, "X")  # the defect: server time read as UTC


@pytest.mark.parametrize("offset", OFFSETS)
def test_recent_deals_in_ledger(offset, cfg):
    sim = ServerSim(offset)
    sim.deals.append(
        dict(ticket=1, symbol="X", time=T - 600, type=1, entry=1, profit=-50.0, position_id=1)
    )
    sim.a["balance"] = 9950.0
    s = snapshot(clocked(sim, cfg, offset), cfg, NOW)
    assert [d["time"] for d in s.deals] == [T - 600]
    assert ledger(cfg, s)["daily"] == {NOW.date().isoformat(): -50.0}
    if offset:
        raw = snapshot(sim, cfg, NOW)
        assert not raw.deals
        with pytest.raises(ValueError, match="history_mismatch"):
            ledger(cfg, raw)


@pytest.mark.parametrize("offset", OFFSETS)
def test_age_seconds(offset, cfg):
    now = time.time()
    sim = ServerSim(offset, lambda: now)
    sim.tick["time"] = int(now) - 3
    r = Registry(
        clocked(sim, cfg, offset, now=time.time), cfg.model_copy(update={"mode": "READ_ONLY"})
    )
    market(r)
    res = asyncio.run(r.server.call_tool("get_tick", {"symbol": "X"})).structured_content
    data = res["data"]
    assert res["ok"] and data["time_basis"] == "utc" and not data["clock_skew"]
    assert 3 <= data["age_seconds"] < 5
    assert data["tick"]["time_utc"] == datetime.fromtimestamp(int(now) - 3, UTC).isoformat()


def test_detection_fails_closed(tmp_path, cfg, prop):
    frozen = ServerSim(10800)
    frozen.call = lambda method, **p: (
        {"time_msc": (T + 7200) * 1000, "symbols": 1}
        if method == "server_time"
        else ServerSim.call(frozen, method, **p)
    )
    b = clocked(frozen, cfg, 0, configured=False)
    with pytest.raises(ValueError, match="server_clock_unknown"):
        b.call("symbol_info_tick", symbol="X")
    status = b.call("server_clock")
    assert status["status"] == "unknown" and not status["ready"]
    assert status["last_probe"]["result"] == "pending"
    s = Store(tmp_path / "local")
    e = Engine(b, cfg, s, lambda: NOW)
    with pytest.raises(ValueError, match="server_clock_unknown"):
        e.prepare(prop, "clock-key")
    assert not frozen.sent
    s.close()
    odd = clocked(ServerSim(5400), cfg, 0, configured=False)
    with pytest.raises(ValueError, match="server_clock_unknown"):
        odd.call("positions_get")
    assert odd.call("server_clock")["last_probe"]["result"] == "not_allowed"


def test_configured_conflict(cfg):
    clock = Ticking()
    b = clocked(ServerSim(10800, clock), cfg, 7200, now=clock)
    with pytest.raises(ValueError, match="server_clock_conflict"):
        b.call("symbol_info_tick", symbol="X")
    status = b.call("server_clock")
    assert status["status"] == "conflict" and status["conflict_offset"] == 10800


def test_us_dst_rule():
    c = Settings(server_offset=7200, server_dst="us")
    clock = ServerClock(c)
    july = datetime(2027, 7, 1, 12, tzinfo=UTC).timestamp()
    assert clock.offset(T) == 7200 and clock.offset(july) == 10800
    assert clock.to_utc(T + 7200) == T and clock.to_utc(july + 10800) == july
    assert clock.to_server(july) == july + 10800
    switch = datetime(2027, 3, 14, 7, tzinfo=UTC).timestamp()
    assert clock.offset(switch - 1) == 7200 and clock.offset(switch) == 10800
    with pytest.raises(ValidationError, match="server_dst_requires_offset"):
        Settings(server_dst="us")
    with pytest.raises(ValidationError, match="server_offset_not_allowed"):
        Settings(server_offset=7200, server_dst="us", server_offsets=[7200])


def test_submit_in_server_time(cfg):
    sim = ServerSim(7200)
    sim.orders.append(dict(ticket=5, symbol="X", type=2, time_expiration=T + 3600))
    b = clocked(sim, cfg, 7200)
    rows = b.call("orders_get")
    assert rows[0]["time_expiration"] == T + 3600
    b.submit(request={"expiration": T + 600}, book=fingerprint(rows))
    sent = sim.sent[0]
    assert sent["clock_offset"] == 7200 and sent["request"]["expiration"] == T + 7800
    assert sent["book"] == fingerprint(ServerSim.call(sim, "orders_get"))
