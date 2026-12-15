"""Policy and inputs shared by native services. No SDK or terminal imports."""

import os
import tomllib
from datetime import datetime
from pathlib import Path
from typing import Annotated, Any, Literal, Protocol, Self

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    PositiveFloat,
    PositiveInt,
    field_validator,
    model_validator,
)

Row = dict[str, Any]
type Symbol = Annotated[str, Field(pattern=r"^[a-zA-Z0-9._#+-]{1,48}$")]
type Side = Literal["buy", "sell"]
type Mode = Literal["READ_ONLY", "PAPER_TRADING", "CONFIRMATION_REQUIRED", "AUTOMATED_DEMO"]
type Action = Literal[
    "open",
    "modify_position",
    "modify_pending_order",
    "close_position",
    "partial_close_position",
    "cancel_order",
]
type Product = Literal[
    "trial_1",
    "trial_2",
    "trial_instant",
    "challenge_1",
    "challenge_2",
    "verification",
    "account_1",
    "account_2",
    "instant",
    "legacy_challenge_1",
    "legacy_account_1",
]
type Offset = Annotated[int, Field(ge=-43200, le=50400, multiple_of=1800)]
type Group = Literal[
    "system",
    "account",
    "market",
    "analytics",
    "portfolio",
    "simulation",
    "ftmo",
    "execution",
    "audit",
]


class Broker(Protocol):
    def submit(self, **params: Any) -> Any: ...
    def call(self, method: str, **params: Any) -> Any: ...


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False, strict=True)


class Limits(Strict):
    trade: PositiveFloat
    daily: PositiveFloat
    drawdown: PositiveFloat
    trailing: bool
    gross: PositiveFloat
    per_symbol: PositiveFloat
    per_class: PositiveFloat
    positions: PositiveInt
    trades: PositiveInt
    requests: PositiveInt
    volume: PositiveFloat
    leverage: PositiveInt
    free_margin: PositiveFloat
    spread_points: PositiveFloat
    deviation: Annotated[int, Field(ge=0)]
    age_seconds: PositiveInt
    min_rr: PositiveFloat
    hours_utc: list[Annotated[int, Field(ge=0, le=23)]] = Field(min_length=1)
    loss_streak: PositiveInt
    cooldown_seconds: Annotated[int, Field(ge=0)]
    commission_lot: Annotated[float, Field(ge=0)]
    swap_lot: Annotated[float, Field(ge=0)]
    correlation: Annotated[float, Field(gt=0, le=1)]
    correlated_risk: PositiveFloat


class Profile(Strict):
    product: Product
    kind: Literal["standard", "swing"]
    version: Literal["2026-12-15"]
    expires: AwareDatetime | None = None
    calendar_until: AwareDatetime | None = None
    news: dict[Symbol, list[AwareDatetime]] = Field(default_factory=dict)
    breaks: dict[Symbol, list[tuple[AwareDatetime, AwareDatetime]]] = Field(default_factory=dict)

    @field_validator("breaks", mode="before")
    @classmethod
    def intervals(
        cls, value: dict[str, list[list[datetime]]]
    ) -> dict[str, list[tuple[datetime, ...]]]:
        if not isinstance(value, dict):
            raise ValueError("invalid_breaks")
        return {s: [tuple(pair) for pair in ranges] for s, ranges in value.items()}

    @model_validator(mode="after")
    def valid(self) -> Self:
        if self.kind == "swing" and self.product not in {
            "trial_2",
            "challenge_2",
            "verification",
            "account_2",
        }:
            raise ValueError("swing_requires_two_step")
        if self.product.startswith("trial") and self.expires is None:
            raise ValueError("trial_expiry_required")
        return self


class Session(Strict):
    start: AwareDatetime
    end: AwareDatetime

    @model_validator(mode="after")
    def valid(self) -> Self:
        if self.end <= self.start:
            raise ValueError("invalid_session")
        return self


class Settings(Strict):
    sessions: dict[Symbol, list[Session]] = Field(default_factory=dict)

    def scheduled(self, symbol: str, when: datetime) -> bool | None:
        if symbol not in self.sessions:
            return None
        return any(interval.start <= when < interval.end for interval in self.sessions[symbol])

    mode: Mode = "READ_ONLY"
    login: PositiveInt | None = None
    server: str = Field(default="", max_length=128)
    currency: str = ""
    initial: PositiveFloat | None = None
    inception: AwareDatetime | None = None
    symbols: dict[Symbol, str] = Field(default_factory=dict)
    limits: Limits | None = None
    profile: Profile | None = None
    broker: Literal["generic", "ftmo"] | None = None
    demo_enabled: bool = False
    public_key: str = Field(default="", pattern="^([a-f0-9]{64})?$")
    groups: list[Group] = Field(
        default=[
            "system",
            "account",
            "market",
            "analytics",
            "portfolio",
            "simulation",
            "ftmo",
            "execution",
            "audit",
        ]
    )
    ttl: Annotated[int, Field(ge=5, le=300)] = 60
    timeout: Annotated[int, Field(ge=1, le=60)] = 15
    calls_minute: Annotated[int, Field(gt=0, le=600)] = 60
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    server_offset: Offset | None = None
    server_dst: Literal["us", "eu"] | None = None
    server_offsets: list[Offset] = Field(default=[0, 3600, 7200, 10800], min_length=1)

    @property
    def live(self) -> bool:
        return self.mode in {"CONFIRMATION_REQUIRED", "AUTOMATED_DEMO"}

    @model_validator(mode="after")
    def policy(self) -> Self:
        if bool(self.login) != bool(self.server):
            raise ValueError("incomplete_account")
        if self.server_dst and self.server_offset is None:
            raise ValueError("server_dst_requires_offset")
        if self.server_offset is not None and not {
            self.server_offset,
            self.server_offset + 3600 * bool(self.server_dst),
        } <= set(self.server_offsets):
            raise ValueError("server_offset_not_allowed")
        if self.profile and not all(
            (self.login, self.server, self.currency, self.inception, self.initial)
        ):
            raise ValueError("profile_account_required")
        if self.profile and self.broker != "ftmo":
            raise ValueError("broker_mismatch")
        if self.mode != "READ_ONLY":
            if not all(
                [
                    self.login,
                    self.server,
                    self.currency,
                    self.initial,
                    self.inception,
                    self.limits,
                    self.symbols,
                    self.broker,
                    *self.symbols.values(),
                ]
            ):
                raise ValueError("explicit_policy_required")
            if (self.broker == "ftmo" or "ftmo" in self.server.lower()) and not self.profile:
                raise ValueError("profile_required")
            if self.live and not self.demo_enabled:
                raise ValueError("demo_disabled")
            if self.mode == "CONFIRMATION_REQUIRED" and not self.public_key:
                raise ValueError("approval_key_required")
        return self


class Proposal(Strict):
    action: Action = "open"
    symbol: Symbol
    ticket: PositiveInt | None = None
    side: Side | None = None
    kind: Literal["market", "limit", "stop", "stop_limit"] = "market"
    volume: PositiveFloat | None = None
    price: PositiveFloat | None = None
    stoplimit: PositiveFloat | None = None
    sl: PositiveFloat | None = None
    tp: PositiveFloat | None = None
    deviation: Annotated[int, Field(ge=0)] = 0
    expiration: AwareDatetime | None = None
    filling: Literal["auto", "fok", "ioc", "return"] = "auto"

    @field_validator("expiration", mode="before")
    @classmethod
    def parse_expiry(cls, value: object) -> object:
        return datetime.fromisoformat(value) if isinstance(value, str) else value

    @model_validator(mode="after")
    def shape(self) -> Self:
        if self.action == "open":
            if self.ticket or not self.side or not self.volume:
                raise ValueError("invalid_open")
            if (self.kind == "market") != (self.price is None) or (self.kind == "stop_limit") != (
                self.stoplimit is not None
            ):
                raise ValueError("invalid_entry")
            if self.kind == "market" and self.expiration:
                raise ValueError("market_expiry")
        else:
            if not self.ticket or self.side or self.kind != "market":
                raise ValueError("invalid_target")
            if (self.action == "partial_close_position") != (self.volume is not None):
                raise ValueError("invalid_close")
            if self.action != "modify_pending_order" and any(
                [self.price, self.expiration, self.stoplimit]
            ):
                raise ValueError("unexpected_price")
            if not self.action.startswith("modify") and (self.sl or self.tp):
                raise ValueError("unexpected_levels")
        return self


def private(path: Path) -> None:
    if path.is_symlink() or path.stat().st_uid != os.getuid() or path.stat().st_mode & 0o077:
        raise PermissionError("private_file_required")


def load(path: Path | None) -> Settings:
    if not path:
        return Settings()
    private(path)
    return Settings.model_validate(tomllib.loads(path.read_text()))


def account(b: Broker, c: Settings) -> Row:
    a: Row = b.call("account_info")
    if c.login and (c.login != a["login"] or c.server != a["server"]):
        raise PermissionError("account_changed")
    if c.currency and a["currency"] != c.currency:
        raise PermissionError("currency_mismatch")
    if c.live and a["trade_mode"] != 0:
        raise PermissionError("demo_only")
    return a


def net(x: Row) -> float:
    return sum(float(x.get(k, 0)) for k in ("profit", "swap", "commission", "fee"))
