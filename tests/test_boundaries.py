from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from conftest import NOW
from hypothesis import given
from hypothesis import strategies as st

from mt5_mcp.domain import Profile, Proposal, Settings, account
from mt5_mcp.ftmo import guard, report
from mt5_mcp.oms import Engine
from mt5_mcp.orders import plan
from mt5_mcp.reconcile import evidence, reconcile
from mt5_mcp.risk import PRAGUE, correlated, grid, ledger
from mt5_mcp.store import Store


@given(st.integers(1, 100000), st.integers(1, 100))
def test_grid_is_exact(v, step):
    assert grid(float(Decimal(v) / 100), float(Decimal(step) / 100)) == (v % step == 0)


@pytest.mark.parametrize(
    "name,bound,reason",
    [
        ("daily", 15, "daily_loss"),
        ("drawdown", 15, "drawdown"),
        ("trade", 15, "trade_risk"),
        ("gross", 15, "gross"),
        ("per_class", 15, "per_class"),
        ("per_symbol", 15, "per_symbol"),
        ("min_rr", 10, "reward_ratio"),
        ("hours_utc", [1], "hours"),
        ("leverage", 1, "volume_or_leverage"),
        ("correlated_risk", 15, "correlation"),
    ],
)
def test_local_limits(sim, cfg, snap, prop, name, bound, reason):
    c = cfg.model_copy(update={"limits": cfg.limits.model_copy(update={name: bound})})
    with pytest.raises(ValueError, match=reason):
        plan(sim, c, snap, prop)


def test_existing_pending_and_correlation(sim, cfg, snap, prop):
    snap.orders.append(
        dict(
            ticket=2,
            symbol="X",
            type=6,
            price_open=110.0,
            price_stoplimit=100.0,
            volume_current=1.0,
            sl=98.0,
        )
    )
    snap.positions.append(
        dict(ticket=1, symbol="X", type=0, volume=1.0, price_current=100.0, sl=98.0)
    )
    assert plan(sim, cfg, snap, prop)["risk"]["portfolio_loss"] == pytest.approx(66.2)
    snap.positions[0]["sl"] = 0
    with pytest.raises(ValueError, match="unbounded_portfolio"):
        plan(sim, cfg, snap, prop)
    sim.call = lambda *args, **kw: []
    assert correlated(sim, {"X": 15}, "Y", 0.9) == 15
    sim.call = lambda *args, **kw: [dict(close=2, time=i) for i in range(40)]
    assert correlated(sim, {"X": 15}, "Y", 0.9) == 15


def test_consecutive_losses_and_cooldown(sim, cfg, snap, prop):
    for i in range(3):
        snap.deals.append(
            dict(ticket=i, time=int(NOW.timestamp()) - 5 + i, entry=1, type=0, profit=-5)
        )
        snap.account["balance"] -= 5
        with pytest.raises(ValueError, match="loss_streak" if i == 2 else "cooldown"):
            plan(sim, cfg, snap, prop)
    snap.deals.append(dict(ticket=7, time=int(NOW.timestamp()), entry=1, type=1, profit=15))
    snap.account["balance"] += 15
    assert ledger(cfg, snap)["streak"] == 0


@pytest.mark.parametrize(
    "date,hours",
    [(datetime(2026, 3, 29, tzinfo=PRAGUE), 23), (datetime(2026, 10, 25, tzinfo=PRAGUE), 25)],
)
def test_prague_rollover(cfg, snap, date, hours):
    next_day = (date + timedelta(days=1)).astimezone(UTC)
    assert (next_day - date.astimezone(UTC)).total_seconds() == 3600 * hours
    c = cfg.model_copy(
        update=dict(
            broker="ftmo",
            profile=Profile(product="challenge_1", kind="standard", version="2026-12-15"),
            inception=date,
        )
    )
    snap.now = next_day
    snap.deals.append(
        dict(ticket=1, time=int(next_day.timestamp()) - 1, entry=0, type=0, profit=100)
    )
    snap.account.update(balance=10100, equity=9900)
    assert report(c, snap)["remaining_daily_loss"] == 100


def test_calendar_and_projected(cfg, snap):
    limits = Profile(
        product="instant",
        kind="standard",
        version="2026-12-15",
        calendar_until=NOW + timedelta(days=1),
        news={"X": []},
        breaks={"X": [[NOW, NOW + timedelta(hours=3)]]},
    )
    c = cfg.model_copy(update=dict(broker="ftmo", profile=limits))
    data = dict(request={"action": 1}, risk=dict(projected=9600), reduction=False)
    with pytest.raises(ValueError, match="restricted_break"):
        guard(c, snap, "X", data)
    with pytest.raises(ValueError, match="calendar_required"):
        guard(c, snap, "Y", data)
    with pytest.raises(ValueError, match="ftmo_loss"):
        guard(
            c.model_copy(update={"profile": limits.model_copy(update={"breaks": {"X": []}})}),
            snap,
            "X",
            data,
        )
    with pytest.raises(ValueError, match="profile_required"):
        report(cfg, snap)
    with pytest.raises(ValueError, match="profile_required"):
        guard(cfg.model_copy(update={"broker": "ftmo"}), snap, "X", data)


@pytest.mark.parametrize(
    "updates",
    [
        dict(demo_enabled=False),
        dict(mode="CONFIRMATION_REQUIRED"),
        dict(broker="ftmo"),
        dict(server="FTMO-Demo"),
        dict(server=""),
        dict(initial=None),
    ],
)
def test_incomplete_policy(cfg, updates):
    with pytest.raises(ValueError):
        Settings(**{**cfg.model_dump(), **updates})


def test_bad_profiles(cfg, sim):
    for product in ("trial_1", "instant"):
        with pytest.raises(ValueError):
            Profile(product=product, kind="swing", version="2026-12-15")
    with pytest.raises(ValueError):
        Profile(product="trial_2", kind="standard", version="2026-12-15")
    for field in ("currency", "server"):
        with pytest.raises(PermissionError):
            account(sim, cfg.model_copy(update={field: "invalid"}))


def test_crash_before_ack(tmp_path, cfg, sim, prop, monkeypatch):
    s = Store(tmp_path / "local")
    e = Engine(sim, cfg, s, lambda: NOW)
    row = e.prepare(prop, "id")

    def crash(**kw):
        raise SystemExit

    monkeypatch.setattr(sim, "submit", crash)
    with pytest.raises(SystemExit):
        e.execute(row["id"])
    assert reconcile(e)["changes"][0]["state"] == "UNKNOWN"
    with pytest.raises(ValueError):
        s.switch(False)
    s.close()


def test_storage_failure_prevents_send(tmp_path, cfg, sim, prop, monkeypatch):
    s = Store(tmp_path / "local")
    e = Engine(sim, cfg, s, lambda: NOW)
    row = e.prepare(prop, "id")
    add = s.add

    def full(kind, **kw):
        if kw.get("state") == "SUBMITTED":
            raise OSError("disk_full")
        return add(kind, **kw)

    monkeypatch.setattr(s, "add", full)
    with pytest.raises(OSError):
        e.execute(row["id"])
    assert not sim.sent
    s.close()


def test_linked_partial():
    fields = dict(magic=1, comment="m", symbol="X")
    row = dict(request=dict(**fields, volume=1, action=1, type=0), state="UNKNOWN")
    deal = dict(**fields, type=0, ticket=3, order=20, volume=0.25)
    assert evidence(row, [], [], [deal])[0] == "PARTIALLY_FILLED"
    assert evidence(row, [dict(**fields, ticket=20)], [], [])[0] == "ACCEPTED"
    assert evidence(row, [], [], [dict(deal, comment="other")])[0] == "UNKNOWN"


def test_expiration_and_shapes():
    base = dict(side="buy", symbol="X", kind="limit", volume=1.0, price=99.0)
    assert Proposal(**base, expiration=NOW.isoformat()).expiration == NOW
    for extra in [
        dict(kind="market", price=None, expiration=NOW),
        dict(action="cancel_order"),
        dict(price=None),
        dict(action="close_position", ticket=1, side=None, volume=None, kind="market"),
        dict(
            action="cancel_order",
            ticket=1,
            side=None,
            volume=None,
            kind="market",
            price=None,
            sl=10,
        ),
    ]:
        with pytest.raises(ValueError):
            Proposal(**{**base, **extra})
