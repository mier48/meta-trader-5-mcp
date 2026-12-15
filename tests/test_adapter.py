"""Run the real subprocess protocol with only the Windows extension replaced."""

import os
import sys
import time
from collections import namedtuple
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from mt5_mcp.bridge import Bridge
from mt5_mcp.domain import Settings
from mt5_mcp.runtime import Runtime, manifest, windows
from mt5_mcp.worker import Gateway, convert, fingerprint

STUB = """
import sys
from collections import namedtuple
from types import SimpleNamespace
def record(**d):
    return namedtuple("Result",d)(**d)
mt=SimpleNamespace(
    __version__="stub",initialize=lambda *a,**kw:True,shutdown=lambda:None,last_error=lambda:(-10001,"stub"),
    account_info=lambda:record(login=123,server="demo",name="private",trade_mode=0,trade_allowed=True,trade_expert=True,balance=10000,equity=10000,margin_free=10000),
    terminal_info=lambda:record(connected=True,trade_allowed=True,path="private"),
    symbol_info=lambda s:record(name=s) if s!="missing" else None,
    symbol_info_tick=lambda s:record(bid=1,ask=2,time=7,time_msc=7500),
    symbols_get=lambda:[record(name="EURUSD",select=True),record(name="HIDDEN",select=False)],
    positions_get=lambda:(),orders_get=lambda:(),
    order_calc_profit=lambda *a: a[-1]-a[-2],order_calc_margin=lambda *a:50,
    order_check=lambda r:record(retcode=0),
    copy_rates_from=lambda s,f,d,n:[record(time=d.timestamp())],
    copy_rates_from_pos=lambda s,f,i,n:[record(time=i)],
    copy_ticks_from=lambda s,d,n,f:[record(time=d.timestamp())],
    history_orders_get=lambda a,b:[],history_deals_get=lambda a,b:[],
    TIMEFRAME_M5=5,COPY_TICKS_ALL=-1)
sys.modules["MetaTrader5"]=mt
from mt5_mcp.worker import main
main()
"""


def test_pipe():
    runtime = Mock()
    runtime.command.return_value = ([sys.executable, "-u", "-c", STUB], dict(os.environ))
    b = Bridge(runtime, Settings())
    try:
        assert b.call("health")["mt5"] == "stub"
        assert b.call("terminal_info") == {"connected": True, "trade_allowed": True}
        assert "name" not in b.call("account_info")
        assert b.call("symbols_get") == ["EURUSD", "HIDDEN"]
        assert b.call("server_time") == {"time_msc": 7500, "symbols": 1}
        assert b.call("symbol_info_tick", symbol="X")["ask"] == 2
        assert b.call("positions_get") == []
        assert b.call("rates", symbol="X", frame="M5", count=2, end=123) == [{"time": 123}]
        assert b.call("rates", symbol="X", frame="M5", count=2, offset=1) == [{"time": 1}]
        assert b.call("ticks", symbol="X", start=1, count=2) == [{"time": 1}]
        assert b.call("history_deals_get", start=1, end=2) == []
        assert b.call("order_check", request={}) == {"retcode": 0}
        args = dict(side=0, symbol="X", volume=1, price=100)
        assert b.call("order_calc_margin", **args) == 50
        assert b.call("order_calc_profit", **args, exit=101) == 1
        with pytest.raises(ValueError, match="timeframe"):
            b.call("rates", frame="FAKE")
        with pytest.raises(ConnectionError, match="ipc"):
            b.call("symbol_info", symbol="missing")
        assert b.metrics["reconnects"] == 1
        with pytest.raises(ValueError, match="adapter_failure"):
            b.call("rates")
        assert b.call("health")
        b.child.kill()
        b.child.wait()
        assert b.call("account_info")["login"] == 123
    finally:
        b.close()


def test_launch(tmp_path):
    r = Runtime(tmp_path / "local", tmp_path / "prefix", tmp_path / "app")
    r.path.mkdir(mode=0o700, parents=True)
    (r.path / "python.exe").touch()
    (r.path / ".digest").write_text(manifest(r.path))
    r.wine.parent.mkdir(parents=True)
    r.wine.touch(mode=0o700)
    with pytest.raises(FileNotFoundError):
        r.command()
    r.terminal.parent.mkdir(parents=True)
    r.terminal.touch()
    with pytest.raises(ValueError):
        r.command()
    (r.prefix / "dosdevices").mkdir()
    (r.prefix / "dosdevices/z:").symlink_to("/")
    cmd, env = r.command()
    assert cmd[1] == windows(r.path / "python.exe")
    assert env["WINEPREFIX"] == str(r.prefix)
    assert not any("TOKEN" in k for k in env)


def test_last_mile():
    mt = Mock(ACCOUNT_TRADE_MODE_DEMO=0, TRADE_ACTION_DEAL=1, TRADE_ACTION_REMOVE=8)
    a = SimpleNamespace(
        login=1,
        server="demo",
        trade_mode=0,
        trade_allowed=True,
        trade_expert=True,
        balance=100,
        equity=100,
        margin_free=100,
    )
    mt.account_info.return_value = a
    mt.terminal_info.return_value = SimpleNamespace(trade_allowed=True)
    mt.symbol_info_tick.return_value = SimpleNamespace(time=int(time.time()), ask=10.0, bid=9.0)
    pos = [namedtuple("Position", "symbol ticket type volume")("X", 100, 0, 1.0)]
    mt.positions_get.return_value = pos
    mt.orders_get.return_value = ()
    g = Gateway(mt, dict(account=[1, "demo"], enabled=True, symbols=["X"]))
    request = dict(action=1, position=100, type=1, volume=0.5, symbol="X")
    args = dict(
        id="id",
        request=request,
        book=fingerprint(convert(pos)),
        buy=False,
        quote=9,
        spread=2,
        tolerance=0,
        age=10,
        deadline=time.time() + 10,
        balance=100,
        min_equity=90,
        min_free=45,
        clock_offset=0,
    )
    mt.order_check.return_value = SimpleNamespace(retcode=0)
    with pytest.raises(PermissionError, match="missing_preflight"):
        g.call("commit", args)
    for update, reason in [
        ({"book": ""}, "portfolio_changed"),
        ({"request": dict(request, volume=2)}, "invalid_reduction"),
        ({"quote": 1}, "quote_changed"),
        ({"deadline": 0}, "snapshot_changed"),
        ({"clock_offset": 7200}, "quote_changed"),
        ({"clock_offset": 100}, "clock_offset"),
        ({"clock_offset": None}, "clock_offset"),
    ]:
        g.call("order_check", {"request": update.get("request", request)})
        with pytest.raises(ValueError, match=reason):
            g.call("commit", {**args, **update})
    for key, value in [("login", 2), ("trade_mode", 2), ("trade_allowed", False)]:
        old = getattr(a, key)
        setattr(a, key, value)
        with pytest.raises(PermissionError):
            g.call("commit", args)
        setattr(a, key, old)
    g.call("order_check", {"request": request})
    mt.order_send.assert_not_called()
    g.call("commit", args)
    with pytest.raises(PermissionError):
        g.call("commit", args)
    mt.order_send.assert_called_once_with(request)


def test_no_retry(cfg, monkeypatch):
    b = Bridge(Mock(), cfg)
    exchange = Mock(side_effect=TimeoutError())
    monkeypatch.setattr(b, "exchange", exchange)
    with pytest.raises(TimeoutError):
        b.submit()
    assert exchange.call_count == 1
