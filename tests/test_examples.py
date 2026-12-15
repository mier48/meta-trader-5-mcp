import tomllib
from pathlib import Path

import pytest

from mt5_mcp.domain import Settings


def test_examples_are_safe(cfg):
    files = list(Path("examples").glob("*.toml"))
    assert len(files) == 6
    for f in files:
        example = tomllib.loads(f.read_text())
        if ".template." in f.name:
            with pytest.raises(ValueError):
                Settings(**example)
            if "limits" in example:
                assert set(example["limits"]) == set(cfg.limits.model_dump())
        else:
            assert Settings(**example).mode == "READ_ONLY"
