"""Append-only local event store, one serialized writer across MCP processes."""

import fcntl
import hashlib
import hmac
import json
import os
import secrets
import sqlite3
import threading
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from .domain import Row, private
from .runtime import directory
from .worker import encode


def digest(data: Any) -> str:
    return hashlib.sha256(encode(data)).hexdigest()


class Store:
    def __init__(self, root: Path):
        self.root = directory(root)
        self.lock = threading.RLock()
        self.kill = root / "HALT"
        self.path = root / "events.sqlite"
        self.head = root / "head"
        self.keyfile = root / "audit.key"
        with self.exclusive():
            if not self.keyfile.exists():
                if self.path.exists():
                    raise PermissionError("missing_audit_key")
                self.create(self.keyfile, secrets.token_bytes(32))
            private(self.keyfile)
            self.key = self.keyfile.read_bytes()
            if len(self.key) != 32:
                raise PermissionError("invalid_key")
            if not self.path.exists():
                self.create(self.path, b"")
            private(self.path)
            self.db = sqlite3.connect(self.path, timeout=5, check_same_thread=False)
            self.db.execute("PRAGMA journal_mode=WAL")
            self.db.execute("PRAGMA synchronous=FULL")
            self.db.execute(
                "CREATE TABLE IF NOT EXISTS events(seq INTEGER PRIMARY KEY, payload BLOB NOT NULL, mac TEXT NOT NULL)"
            )
            self.db.commit()
            self.verify()

    @staticmethod
    def create(path: Path, data: bytes) -> None:
        with os.fdopen(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "wb") as file:
            file.write(data)
            file.flush()
            os.fsync(file.fileno())

    @contextmanager
    def exclusive(self) -> Iterator[None]:
        with (
            self.lock,
            os.fdopen(
                os.open(self.root / "writer.lock", os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600),
                "r+",
            ) as handle,
        ):
            fcntl.flock(handle, fcntl.LOCK_EX)
            yield

    def mac(self, prev: str, n: int, data: bytes) -> str:
        return hmac.digest(self.key, prev.encode() + n.to_bytes(8, "big") + data, "sha256").hex()

    def verify(self) -> list[Row]:
        events: list[Row] = []
        prev = ""
        for n, data, mac in self.db.execute("SELECT seq,payload,mac FROM events ORDER BY seq"):
            if n != len(events) + 1 or not hmac.compare_digest(self.mac(prev, n, data), mac):
                raise PermissionError("audit_corrupt")
            events.append(json.loads(data))
            prev = mac
        if prev != (self.head.read_text() if self.head.exists() else ""):
            raise PermissionError("audit_head_mismatch")
        self.tail = prev
        self.count = len(events)
        return events

    def add(self, kind: str, **fields: Any) -> Row:
        event = dict(
            timestamp=datetime.now(UTC).isoformat(),
            correlation_id=uuid.uuid4().hex,
            kind=kind,
            **fields,
        )
        data = encode(event)
        n = self.count + 1
        mac = self.mac(self.tail, n, data)
        with self.db:
            self.db.execute("INSERT INTO events VALUES(?,?,?)", (n, data, mac))
        temp = self.root / (uuid.uuid4().hex + ".tmp")
        self.create(temp, mac.encode())
        temp.replace(self.head)
        self.tail = mac
        self.count = n
        return event

    def halt(self) -> None:
        try:
            self.create(self.kill, b"halt")
        except FileExistsError:
            pass

    def switch(self, active: bool) -> None:
        if active:
            self.halt()
        with self.exclusive():
            events = self.verify()
            if not active and any(x["state"] in UNCERTAIN for x in latest(events).values()):
                raise ValueError("unresolved")
            self.add("switch", active=active)
            if not active:
                self.kill.unlink(missing_ok=True)

    def close(self) -> None:
        self.db.close()


UNCERTAIN = {"SUBMITTED", "UNKNOWN", "PARTIALLY_FILLED", "ACCEPTED"}


def latest(events: list[Row]) -> dict[str, Row]:
    return {e["id"]: e for e in events if e["kind"] == "intent"}
