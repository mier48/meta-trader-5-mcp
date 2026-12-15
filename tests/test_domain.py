import pytest

from mt5_mcp.domain import Proposal, Settings, load


def test_defaults_and_permissions(tmp_path):
    assert not load(None).live
    f = tmp_path / "config.toml"
    f.write_text('mode="READ_ONLY"')
    f.chmod(0o644)
    with pytest.raises(PermissionError):
        load(f)
    f.chmod(0o600)
    assert load(f) == Settings()
    with pytest.raises(ValueError):
        Settings(mode="AUTOMATED_DEMO")


@pytest.mark.parametrize(
    "args",
    [
        {},
        {"side": "buy", "volume": float("inf")},
        {"ticket": 1, "action": "close_position", "volume": 2},
        {"side": "buy", "volume": True},
        {"action": "modify_position", "ticket": 1, "sl": 0},
    ],
)
def test_bad_proposal(args):
    with pytest.raises(ValueError):
        Proposal(symbol="EURUSD", **args)
