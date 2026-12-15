import os
import secrets
import selectors
import subprocess
import threading
import time
from typing import Any

from .domain import Settings
from .runtime import Runtime
from .worker import MAX_FRAME, READ, encode, sign, verify


class Bridge:
    def __init__(self, runtime: Runtime, settings: Settings):
        self.runtime = runtime
        self.cfg = settings
        self.child: subprocess.Popen[bytes] | None = None
        self.lock = threading.RLock()
        self.identity = [settings.login, settings.server] if settings.login else None
        self.metrics = {"calls": 0, "errors": 0, "reconnects": 0, "latency_ms": 0}

    def start(self) -> None:
        command, env = self.runtime.command()
        self.key = secrets.token_bytes(32)
        self.seq = 0
        bootstrap = (
            encode(
                dict(
                    key=self.key.hex(),
                    enabled=self.cfg.live,
                    account=self.identity,
                    symbols=list(self.cfg.symbols),
                )
            )
            + b"\n"
        )
        if len(bootstrap) > 8192:
            raise ValueError("bootstrap_size")
        self.child = subprocess.Popen(
            command,
            env=env,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=None,
            bufsize=0,
        )
        assert self.child.stdin
        if self.child.stdin.write(bootstrap) != len(bootstrap):
            raise ConnectionError("bootstrap_failed")

    def close(self) -> None:
        with self.lock:
            if child := self.child:
                self.child = None
                if child.stdin:
                    child.stdin.close()
                try:
                    child.wait(timeout=1)
                except subprocess.TimeoutExpired:
                    child.kill()
                    child.wait(timeout=3)
                if child.stdout:
                    child.stdout.close()

    def exchange(self, m: str, p: dict[str, Any]) -> Any:
        if not self.child or self.child.poll() is not None:
            self.close()
            self.start()
        child = self.child
        assert child and child.stdin and child.stdout
        self.seq += 1
        data = sign(self.key, self.seq, "request", [m, p])
        if len(data) > 65536:
            raise ValueError("request_size")
        deadline = time.monotonic() + self.cfg.timeout
        buf = bytearray()
        with selectors.DefaultSelector() as sel:
            os.set_blocking(child.stdin.fileno(), False)
            sel.register(child.stdin, selectors.EVENT_WRITE)
            while data:
                if not sel.select(deadline - time.monotonic()):
                    raise TimeoutError("bridge_write")
                n = os.write(child.stdin.fileno(), data)
                data = data[n:]
            sel.unregister(child.stdin)
            sel.register(child.stdout, selectors.EVENT_READ)
            while not buf.endswith(b"\n"):
                if not sel.select(deadline - time.monotonic()):
                    raise TimeoutError("bridge_read")
                chunk = os.read(child.stdout.fileno(), 65536)
                if not chunk:
                    raise ConnectionError("bridge_closed")
                buf.extend(chunk)
                if len(buf) > MAX_FRAME:
                    raise ValueError("response_size")
        reply = verify(self.key, self.seq, "response", bytes(buf))
        if reply.get("error") == "ipc":
            raise ConnectionError(f"ipc_{reply['code']}")
        if "error" in reply:
            raise ValueError(reply["error"])
        result = reply["data"]
        if m == "account_info":
            self.identity = [result["login"], result["server"]]
        return result

    def call(self, method: str, **params: Any) -> Any:
        if method not in READ | {"health"}:
            raise PermissionError("unknown_method")
        return self._invoke(method, params, method != "order_check")

    def submit(self, **params: Any) -> Any:
        if not self.cfg.live:
            raise PermissionError("disabled")
        return self._invoke("commit", params, False)

    def _invoke(self, m: str, p: dict[str, Any], retry: bool) -> Any:
        with self.lock:
            started = time.monotonic()
            try:
                for attempt in range(2):
                    self.metrics["calls"] += 1
                    try:
                        return self.exchange(m, p)
                    except (OSError, ValueError) as e:
                        self.metrics["errors"] += 1
                        self.close()
                        if (
                            not retry
                            or attempt
                            or not isinstance(e, (ConnectionError, TimeoutError))
                        ):
                            raise
                        self.metrics["reconnects"] += 1
            finally:
                self.metrics["latency_ms"] += round((time.monotonic() - started) * 1000)
