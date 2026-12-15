from datetime import UTC, datetime, timedelta

import pytest

from mt5_mcp.domain import Profile
from mt5_mcp.ftmo import guard, report
from mt5_mcp.risk import PRAGUE


@pytest.mark.parametrize(
    "product,day,model,target,days",
    [
        ("trial_2", 500, "static", 500, 2),
        ("trial_1", 300, "eod_balance", 500, None),
        ("verification", 500, "static", 500, 4),
        ("trial_instant", 300, "intraday_balance", None, None),
        ("account_2", 500, "static", None, None),
        ("challenge_1", 300, "eod_balance", 1000, None),
    ],
)
def test_rules(cfg, snap, product, day, model, target, days):
    profile = Profile(
        product=product, kind="standard", version="2026-12-15", expires=snap.now + timedelta(days=1)
    )
    r = report(cfg.model_copy(update=dict(profile=profile, broker="ftmo")), snap)
    assert r["remaining_daily_loss"] == day and r["model"] == model
    assert (r["objectives"]["target"], r["objectives"]["minimum_days"]) == (target, days)


def test_news(cfg, snap):
    p = Profile(
        product="account_1",
        kind="standard",
        version="2026-12-15",
        calendar_until=snap.now + timedelta(hours=1),
        news={"X": [snap.now]},
        breaks={"X": []},
    )
    c = cfg.model_copy(update=dict(profile=p, broker="ftmo"))
    with pytest.raises(ValueError, match="restricted_news"):
        guard(c, snap, "X", dict(request={"action": 1}, reduction=True))
    assert guard(c, snap, "X", dict(request={"action": 8}, reduction=True))["reduction"]


def test_dst_and_legacy(cfg, snap):
    assert [datetime(2026, m, 1, tzinfo=UTC).astimezone(PRAGUE).hour for m in (1, 7)] == [1, 2]
    snap.deals.extend(
        dict(
            ticket=i,
            time=int((snap.now - timedelta(days=3 - i)).timestamp()),
            profit=v,
            type=0,
            entry=0,
        )
        for i, v in enumerate([100, 100, -50])
    )
    snap.account["balance"] = 10150
    for name, met in [("legacy_account_1", True), ("account_1", False)]:
        profile = Profile(product=name, kind="standard", version="2026-12-15")
        data = report(cfg.model_copy(update=dict(profile=profile, broker="ftmo")), snap)
        assert data["objectives"]["consistency_met"] == met
        assert data["maximum_loss_floor"] == 9200
