import pytest

from mt5_mcp.cli import execute, parser


def test_local_commands(tmp_path):
    def run(*args):
        return execute(parser().parse_args(["--home", str(tmp_path / "local"), *args]))

    assert run("config", "validate")["mode"] == "READ_ONLY"
    assert "place_order" not in run("tools", "list")
    assert run("doctor")["arch"]
    assert run("kill-switch", "activate")["halted"]
    with pytest.raises(ValueError):
        run("kill-switch", "reset")
    assert not run("kill-switch", "reset", "--acknowledge")["halted"]
    assert run("audit", "inspect")["verified"]
    assert run("restart")["requested"] == "restart"
