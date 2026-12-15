from unittest.mock import Mock

import pytest

from mt5_mcp.bridge import Bridge
from mt5_mcp.domain import Settings
from mt5_mcp.worker import Gateway, sign, verify


def test_transport():
    frame = sign(b"a", 1, "request", ["health", {}])
    assert verify(b"a", 1, "request", frame) == ["health", {}]
    for args in [
        (b"x", 1, "request", frame),
        (b"a", 2, "request", frame),
        (b"a", 1, "response", frame),
        (b"a", 1, "request", frame[:-2] + b"x\\n"),
    ]:
        with pytest.raises(ValueError):
            verify(*args)


def test_reconnect(monkeypatch):
    b = Bridge(Mock(), Settings())
    e = Mock(side_effect=[ConnectionError(), 123])
    monkeypatch.setattr(b, "exchange", e)
    assert b.call("account_info") == 123
    assert b.metrics["reconnects"] == 1
    with pytest.raises(PermissionError):
        b.call("order_send")
    with pytest.raises(PermissionError):
        b.submit()
    with pytest.raises(PermissionError):
        Gateway(Mock(), {}).call("commit", {})
    with pytest.raises(ValueError):
        Gateway(Mock(), {}).call("eval", {})
