from datetime import UTC, datetime, timedelta

import pytest

from mt5_mcp.domain import Limits, Proposal, Settings
from mt5_mcp.risk import Snapshot

NOW = datetime(2026, 12, 15, 12, tzinfo=UTC)


class Sim:
    def __init__(self):
        self.now = NOW
        self.a = dict(
            login=123,
            server="demo",
            trade_mode=0,
            company="sim",
            margin_mode=2,
            balance=10000.0,
            equity=10000.0,
            margin_free=10000.0,
            currency="USD",
            leverage=30,
            trade_allowed=True,
            trade_expert=True,
        )
        self.pos = []
        self.orders = []
        self.deals = []
        self.tick = dict(time=int(NOW.timestamp()), ask=100.0, bid=99.99)
        self.info = dict(
            point=0.01,
            trade_mode=4,
            trade_exemode=2,
            filling_mode=3,
            order_mode=127,
            volume_min=0.01,
            volume_max=10.0,
            volume_step=0.01,
            trade_tick_size=0.01,
            trade_stops_level=1,
            trade_freeze_level=0,
            expiration_mode=15,
        )
        self.sent = []
        self.retcode = 10009
        self.check = 0

    def call(self, method, **p):
        if method == "order_calc_profit":
            return (p["exit"] - p["price"]) * (-1 if p["side"] else 1) * p["volume"] * 10
        if method == "order_calc_margin":
            return p["volume"] * 50
        if method == "rates":
            return [
                dict(time=i * 60, close=i + 1, high=i + 2, low=i + 0.5, tick_volume=10)
                for i in range(p["count"])
            ]
        return {
            "account_info": self.a,
            "terminal_info": {"connected": True, "trade_allowed": True, "tradeapi_disabled": False},
            "symbol_info": self.info,
            "symbol_info_tick": self.tick,
            "positions_get": self.pos,
            "orders_get": self.orders,
            "history_deals_get": self.deals,
            "history_orders_get": [],
            "order_check": {"retcode": self.check},
            "symbols_get": ["X"],
            "server_clock": {"status": "ok", "ready": True, "offset_seconds": 0},
        }[method]

    def submit(self, **p):
        self.sent.append(p)
        if not self.retcode:
            raise TimeoutError()
        return dict(retcode=self.retcode, order=321, deal=654)


@pytest.fixture
def sim():
    return Sim()


@pytest.fixture
def cfg():
    return Settings(
        mode="AUTOMATED_DEMO",
        demo_enabled=True,
        login=123,
        server="demo",
        symbols={"X": "CFD"},
        currency="USD",
        initial=10000.0,
        inception=NOW - timedelta(days=20),
        broker="generic",
        limits=Limits(
            trade=100,
            daily=200,
            drawdown=500,
            trailing=False,
            gross=300,
            per_symbol=200,
            per_class=250,
            positions=5,
            trades=10,
            requests=100,
            volume=2,
            leverage=50,
            free_margin=100,
            spread_points=3,
            deviation=2,
            age_seconds=10,
            min_rr=1,
            hours_utc=list(range(24)),
            loss_streak=3,
            cooldown_seconds=60,
            commission_lot=1,
            swap_lot=1,
            correlation=0.8,
            correlated_risk=200,
        ),
    )


@pytest.fixture
def snap(sim):
    return Snapshot(NOW, sim.a, sim.pos, sim.orders, sim.deals)


@pytest.fixture
def prop():
    return Proposal(symbol="X", side="buy", volume=1.0, sl=98.0, tp=104.0)
