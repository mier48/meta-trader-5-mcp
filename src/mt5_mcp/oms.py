"""Durable intents. Never retry a submission, even after a timeout."""

import uuid
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from .domain import Broker, Proposal, Row, Settings, account
from .ftmo import guard
from .orders import plan
from .paper import Paper
from .risk import Snapshot, finite, require
from .store import Store, digest, latest
from .worker import encode, fingerprint


def utcnow() -> datetime:
    return datetime.now(UTC)


TRANSITIONS = {
    "CREATED": {"VALIDATED", "REJECTED"},
    "VALIDATED": {"APPROVED", "AWAITING_APPROVAL", "REJECTED"},
    "AWAITING_APPROVAL": {"APPROVED", "REJECTED"},
    "APPROVED": {"SUBMITTED", "REJECTED"},
    "SUBMITTED": {"UNKNOWN", "FILLED", "FAILED", "PARTIALLY_FILLED", "ACCEPTED", "CANCELLED"},
    "ACCEPTED": {"FILLED", "CANCELLED", "PARTIALLY_FILLED"},
    "PARTIALLY_FILLED": {"FILLED", "CANCELLED"},
    "UNKNOWN": {"FILLED", "ACCEPTED", "PARTIALLY_FILLED", "CANCELLED"},
}


def signed(row: Row) -> bytes:
    return encode(
        {
            k: row[k]
            for k in (
                "id",
                "account",
                "login",
                "server",
                "currency",
                "policy",
                "proposal",
                "request",
                "expires",
                "book",
                "quote",
                "risk",
            )
        }
    )


def snapshot(b: Broker, c: Settings, now: datetime, *, history: bool = True) -> Snapshot:
    a = account(b, c)
    require(b.call("terminal_info")["connected"], "disconnected")
    pos = b.call("positions_get")
    orders = b.call("orders_get")
    deals = (
        b.call("history_deals_get", start=int(c.inception.timestamp()), end=int(now.timestamp()))
        if history and c.inception
        else []
    )
    require(a["login"] == account(b, c)["login"], "account_changed")
    return Snapshot(now, a, pos, orders, deals)


def status(result: Row, p: Proposal) -> str:
    code = result.get("retcode")
    if code == 10009:
        if p.action == "cancel_order":
            return "CANCELLED"
        if p.action == "open" and p.kind != "market":
            return "ACCEPTED"
        return "FILLED"
    if code == 10008:
        return "ACCEPTED"
    if code == 10010:
        return "PARTIALLY_FILLED"
    if code in {
        10004,
        10006,
        10013,
        10014,
        10015,
        10016,
        10017,
        10018,
        10019,
        10020,
        10021,
        10022,
        10024,
        10026,
        10027,
        10029,
        10030,
        10033,
        10034,
        10035,
        10036,
        10038,
        10039,
        10040,
        10041,
        10042,
        10043,
        10044,
        10045,
        10046,
    }:
        return "FAILED"
    return "UNKNOWN"


class Engine:
    def __init__(
        self, b: Broker, c: Settings, store: Store, clock: Callable[[], datetime] = utcnow
    ):
        self.b, self.c, self.store, self.clock = b, c, store, clock
        self.policy = digest(c.model_dump(mode="json"))
        self.scope = digest([c.login, c.server, "paper" if c.mode == "PAPER_TRADING" else "mt5"])
        with store.exclusive():
            events = store.verify()
            if not any(
                e.get("policy") == self.policy and e["kind"] == "configuration" for e in events
            ):
                store.add(
                    "configuration",
                    policy=self.policy,
                    account=self.scope,
                    config=c.model_dump(mode="json"),
                )

    def change(self, row: Row, state: str, **fields: Any) -> Row:
        require(state in TRANSITIONS[row["state"]], "illegal_transition")
        data = {**row, "state": state, **fields}
        return self.store.add(
            "intent",
            **{k: v for k, v in data.items() if k not in ("kind", "timestamp", "correlation_id")},
        )

    def current(self) -> Snapshot:
        from .risk import PRAGUE

        with self.store.exclusive():
            events = self.store.verify()
            s = snapshot(self.b, self.c, self.clock())
            day = s.now.astimezone(PRAGUE if self.c.profile else UTC).date().isoformat()
            s.requests = sum(
                x["kind"] == "request" and x["account"] == self.scope and x["day"] == day
                for x in events
            )
            self.store.add(
                "snapshot",
                account=self.scope,
                balance=s.account["balance"],
                equity=s.account["equity"],
                day=day,
                requests=s.requests,
            )
            return s

    def get(self, events: list[Row], ident: str) -> Row:
        row = latest(events).get(ident)
        if not row or row["account"] != self.scope or row["policy"] != self.policy:
            raise ValueError("intent_not_found")
        return row

    def prepare(self, p: Proposal, key: str) -> Row:
        with self.store.exclusive():
            events = self.store.verify()
            require(self.c.mode != "READ_ONLY", "read_only")
            data = p.model_dump(mode="json")
            for old in latest(events).values():
                if old["account"] == self.scope and old["key"] == key:
                    require(
                        old["proposal"] == data and old["policy"] == self.policy,
                        "idempotency_conflict",
                    )
                    return old
            row = self.store.add(
                "intent",
                id=uuid.uuid4().hex,
                account=self.scope,
                policy=self.policy,
                login=self.c.login,
                server=self.c.server,
                currency=self.c.currency,
                state="CREATED",
                key=key,
                proposal=data,
                tool=p.action,
                expires=self.clock().timestamp() + self.c.ttl,
            )
            try:
                checked = self.validate(row, p, events)
                row = self.change(row, "VALIDATED", **checked)
                return self.change(
                    row,
                    "AWAITING_APPROVAL" if self.c.mode == "CONFIRMATION_REQUIRED" else "APPROVED",
                )
            except Exception as exc:
                self.reject(row, exc)
                raise

    def reject(self, row: Row, err: Exception) -> None:
        error = str(err) if type(err) in (ValueError, PermissionError) else type(err).__name__
        if error in (
            "daily_loss",
            "drawdown",
            "ftmo_loss",
            "account_changed",
            "currency_mismatch",
            "profile_required",
            "unbounded_portfolio",
            "demo_only",
            "history_mismatch",
        ):
            self.store.halt()
        self.change(row, "REJECTED", error=error[:80])

    def approve(self, ident: str, signature: str) -> Row:
        with self.store.exclusive():
            row = self.get(self.store.verify(), ident)
            require(
                row["state"] == "AWAITING_APPROVAL" and row["expires"] > self.clock().timestamp(),
                "approval_invalid",
            )
            try:
                Ed25519PublicKey.from_public_bytes(bytes.fromhex(self.c.public_key)).verify(
                    bytes.fromhex(signature), signed(row)
                )
            except (InvalidSignature, ValueError) as err:
                raise ValueError("bad_signature") from err
            return self.change(row, "APPROVED", signature=signature)

    def validate(self, row: Row, p: Proposal, events: list[Row]) -> Row:
        c = self.c
        now = self.clock()
        require(row["expires"] > now.timestamp(), "expired")
        clock = self.b.call("server_clock")
        require(clock.get("ready") is True, "server_clock_" + str(clock.get("status")))
        require(c.live or isinstance(self.b, Paper), "demo_mode_required")
        limits = c.limits
        if not limits:
            raise ValueError("limits_required")
        reducing = p.action in ("cancel_order", "close_position", "partial_close_position")
        active = [
            e
            for e in latest(events).values()
            if e["account"] == self.scope and e["id"] != row["id"]
        ]
        if not reducing:
            require(not self.store.kill.exists(), "halted")
            for e in active:
                require(
                    e["state"] not in {"UNKNOWN", "SUBMITTED", "PARTIALLY_FILLED"}, "unresolved"
                )
                if e["state"] in {"FILLED", "ACCEPTED"} and e["expires"] > now.timestamp():
                    require(row["proposal"] != e["proposal"], "duplicate_proposal")
                if (
                    e["state"] in {"APPROVED", "AWAITING_APPROVAL"}
                    and e["expires"] > now.timestamp()
                    and not e["reduction"]
                ):
                    raise ValueError("reserved")
        s = snapshot(self.b, c, now, history=not reducing)
        if not reducing:
            for prior in active:
                if prior["state"] == "ACCEPTED":
                    require(
                        any(order.get("magic") == prior["request"]["magic"] for order in s.orders),
                        "reconcile_required",
                    )
        if c.live:
            t = self.b.call("terminal_info")
            require(
                t["trade_allowed"]
                and not t["tradeapi_disabled"]
                and s.account["trade_allowed"]
                and s.account["trade_expert"],
                "trading_disabled",
            )
            if "ftmo" in str(s.account.get("company", "")).lower():
                require(c.profile, "profile_required")
        from .risk import PRAGUE

        tz = PRAGUE if c.profile else UTC
        day = now.astimezone(tz).date().isoformat()
        s.requests = sum(
            e["kind"] == "request" and e["account"] == self.scope and e["day"] == day
            for e in events
        )
        require(
            s.requests + 2 <= min(limits.requests, 2000 if c.profile else limits.requests),
            "request_budget",
        )
        result = plan(self.b, c, s, p)
        compliance = guard(c, s, p.symbol, result)
        req = result["request"]
        req.update(comment="mm" + row["id"][:24], magic=int(row["id"][:12], 16))
        self.store.add("request", account=self.scope, day=day, op="check", id=row["id"])
        check = self.b.call("order_check", request=req)
        self.store.add(
            "check",
            account=self.scope,
            id=row["id"],
            retcode=check["retcode"],
            risk=result["risk"],
            compliance=compliance,
            equity=s.account["equity"],
            balance=s.account["balance"],
        )
        require(check["retcode"] == 0, "broker_check")
        final_time = self.clock()
        require(
            0 <= (final_time - now).total_seconds() <= limits.age_seconds
            and final_time.astimezone(tz).date() == now.astimezone(tz).date()
            and final_time.hour == now.hour,
            "snapshot_expired",
        )
        return {
            **result,
            "quote": result.get("quote"),
            "check": check["retcode"],
            "compliance": compliance,
            "book": fingerprint(s.positions + s.orders),
            "balance": finite(s.account["balance"]),
            "equity": finite(s.account["equity"]),
            "day": day,
            "snapshot_time": now.timestamp(),
        }

    def execute(self, ident: str) -> Row:
        with self.store.exclusive():
            events = self.store.verify()
            row = self.get(events, ident)
            if row["state"] not in {"APPROVED", "AWAITING_APPROVAL"}:
                return row
            require(row["state"] == "APPROVED", "approval_required")
            p = Proposal.model_validate_json(encode(row["proposal"]))
            try:
                checked = self.validate(row, p, events)
                require(
                    row["request"] == checked["request"]
                    and (p.action == "cancel_order" or row["book"] == checked["book"]),
                    "intent_changed",
                )
                if row["quote"] is not None:
                    require(
                        abs(row["quote"] - checked["quote"]) <= row["tolerance"], "price_changed"
                    )
                require(
                    checked["risk"].get("loss", 0) <= row["risk"].get("loss", 0) + 1e-8,
                    "risk_increased",
                )

                require(self.c.live or isinstance(self.b, Paper), "demo_mode_required")
            except Exception as exc:
                self.reject(row, exc)
                raise
            self.store.add("request", account=self.scope, day=checked["day"], op="submit", id=ident)
            row = self.change(row, "SUBMITTED", revalidation=checked)
            try:
                result = self.send(row, checked)
                final = status(result, p)
            except Exception as exc:
                result = {"error": type(exc).__name__}
                final = "UNKNOWN"
            if final == "UNKNOWN":
                self.store.halt()
            observation: Row = {}
            if final not in {"UNKNOWN", "FAILED"}:
                try:
                    observation = self.observe(checked["request"], result)
                except Exception as exc:
                    self.store.halt()
                    observation = {"verified": False, "error": type(exc).__name__}
            return self.change(row, final, result=result, observation=observation)

    def observe(self, req: Row, result: Row) -> Row:
        """Corroborate an acknowledgement without inferring rejection from missing history."""
        s = snapshot(self.b, self.c, self.clock())
        action = req["action"]

        def target(x: Row) -> bool:
            return bool(
                x["symbol"] == req["symbol"]
                and x["ticket"] == req.get("order", req.get("position"))
            )

        if action == 8:
            matched = not any(target(x) for x in s.orders)
        elif action in (6, 7):
            book = s.positions if action == 6 else s.orders
            matched = any(
                target(x)
                and x["sl"] == req["sl"]
                and x["tp"] == req["tp"]
                and (action == 6 or x["price_open"] == req["price"])
                for x in book
            )
        elif action == 5:
            matched = any(
                x["ticket"] == result.get("order")
                and x["symbol"] == req["symbol"]
                and x.get("magic") == req["magic"]
                for x in s.orders
            )
        else:
            matched = any(
                x["symbol"] == req["symbol"]
                and x.get("magic") == req["magic"]
                and (x["ticket"] == result.get("deal") or x.get("order") == result.get("order"))
                for x in s.deals
            )
        return dict(
            verified=matched,
            book=fingerprint(s.positions + s.orders),
            equity=s.account["equity"],
            balance=s.account["balance"],
        )

    def send(self, row: Row, checked: Row) -> Row:
        limits = self.c.limits
        assert limits
        require(checked["reduction"] or not self.store.kill.exists(), "halted")
        deadline = min(row["expires"], checked["snapshot_time"] + limits.age_seconds)
        require(self.clock().timestamp() < deadline, "expired")
        args = {
            k: checked.get(k)
            for k in ("request", "quote", "book", "buy", "tolerance", "spread", "balance")
        }
        reduce = checked["reduction"]
        args.update(
            id=row["id"],
            deadline=deadline,
            age=limits.age_seconds,
            min_equity=-1e30 if reduce else checked["equity"],
            min_free=-1e30
            if reduce
            else limits.free_margin + checked["risk"]["margin"] + checked["risk"]["pending_margin"],
        )
        result: Row = self.b.submit(**args)
        return result
