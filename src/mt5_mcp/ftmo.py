"""Versioned CFD rules. Eligibility metrics never constitute automatic approval."""

from .domain import Row, Settings
from .risk import Snapshot, finite, ledger, require

SOURCES = [
    "https://ftmo.com/" + p
    for p in (
        "en/trading-objectives/",
        "en/ftmo-free-trial/",
        "en/blog/trading-updates/trading-update-8-oct-2026/",
        "faq/can-i-trade-news/",
        "faq/can-i-hold-positions-overnight-or-over-the-weekend/",
        "en/forbidden-trading-practices/",
        "en/faq/what-is-the-swing-account-type-and-how-does-it-work/",
    )
]


def report(c: Settings, s: Snapshot) -> Row:
    profile = c.profile
    if not profile or not c.initial:
        raise ValueError("profile_required")
    d = ledger(c, s)
    product = profile.product
    instant = "instant" in product
    two = product.endswith("_2") or product == "verification"
    daily = 0.05 if two else 0.03
    start = c.initial
    floor = (start if two else d["peak"] if instant else d["eod"]) - 0.1 * start
    day_floor = d["midnight"] - daily * start
    equity = finite(s.account["equity"])
    pnl = finite(s.account["balance"]) - start
    target = {
        "trial_1": 0.05,
        "trial_2": 0.05,
        "challenge_1": 0.1,
        "legacy_challenge_1": 0.1,
        "challenge_2": 0.1,
        "verification": 0.05,
    }.get(product)
    minimum = {"trial_2": 2, "challenge_2": 4, "verification": 4}.get(product)
    ratio = None if two else 0.3 if instant else 0.5
    positive = sum(max(v, 0.0) for v in d["daily"].values())
    denominator = positive if product.startswith("legacy") else pnl
    best = max([0.0, *d["daily"].values()])
    observed = best / denominator if denominator > 0 else None
    restricted = profile.kind == "standard" and ("account" in product or instant)
    expired = bool(profile.expires and s.now >= profile.expires)
    inactive = False
    if profile.product.startswith("trial") and profile.expires:
        first_deadline = profile.expires.timestamp() - 7 * 86400
        inactive = s.now.timestamp() >= first_deadline and not any(
            x["type"] in (0, 1) and x["entry"] in (0, 2) and x["time"] < first_deadline
            for x in s.deals
        )
    return dict(
        product=product,
        kind=profile.kind,
        version=profile.version,
        verified="2026-12-15",
        sources=SOURCES,
        day=d["today"],
        timezone="Europe/Prague",
        equity=equity,
        balance_at_midnight=d["midnight"],
        daily_floor=day_floor,
        daily_loss=d["midnight"] - equity,
        remaining_daily_loss=equity - day_floor,
        maximum_loss_floor=floor,
        drawdown=round(floor + 0.1 * start - equity, 8),
        remaining_drawdown=equity - floor,
        model="static" if two else "intraday_balance" if instant else "eod_balance",
        below_floor=equity < max(day_floor, floor),
        expired=expired,
        trial_inactive_estimate=inactive,
        restricted=restricted,
        objectives=dict(
            target=target * start if target else None,
            profit=pnl,
            target_met=(not s.positions and pnl >= target * start) if target else None,
            minimum_days=minimum,
            trading_days=d["days"],
            consistency_limit=ratio,
            denominator="positive_days" if product.startswith("legacy") else "total",
            best_day=best,
            share=observed,
            consistency_met=bool(observed is not None and observed <= ratio) if ratio else None,
        ),
        requests_local=s.requests,
        external_requests_known=False,
    )


def guard(c: Settings, s: Snapshot, symbol: str, plan: Row) -> Row:
    if c.broker != "ftmo":
        return {"applicable": False}
    profile = c.profile
    if not profile:
        raise ValueError("profile_required")
    cancel = plan["request"]["action"] == 8
    restricted = profile.kind == "standard" and (
        "account" in profile.product or "instant" in profile.product
    )
    if restricted and not cancel:
        require(
            profile.calendar_until
            and profile.calendar_until > s.now
            and symbol in profile.news
            and symbol in profile.breaks,
            "calendar_required",
        )
        require(
            all(abs((n - s.now).total_seconds()) > 120 for n in profile.news[symbol]),
            "restricted_news",
        )
        if not plan["reduction"]:
            for start, end in profile.breaks[symbol]:
                require(start < end, "calendar_invalid")
                if (end - start).total_seconds() > 7200:
                    require(
                        not start.timestamp() - c.ttl <= s.now.timestamp() < end.timestamp(),
                        "restricted_break",
                    )
    if plan["reduction"]:
        return {"reduction": True, "restricted": restricted}
    data = report(c, s)
    require(not data["expired"], "profile_expired")
    require(not data["trial_inactive_estimate"], "trial_inactivity")
    require(
        plan["risk"]["projected"] > max(data["daily_floor"], data["maximum_loss_floor"]),
        "ftmo_loss",
    )
    return data
