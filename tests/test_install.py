import hashlib
import io
import zipfile

import pytest

from mt5_mcp import runtime


def test_install(tmp_path, monkeypatch):
    z = io.BytesIO()
    with zipfile.ZipFile(z, "w") as f:
        f.writestr("python.exe", "example")
    blob = z.getvalue()
    monkeypatch.setattr(runtime, "ARTIFACTS", {hashlib.sha256(blob).hexdigest(): "https://test"})
    monkeypatch.setattr(runtime.urllib.request, "urlopen", lambda *a, **kw: io.BytesIO(blob))
    r = runtime.Runtime(tmp_path / "local", tmp_path, tmp_path)
    assert not r.doctor()["wine"]
    assert r.install() == r.install()
    assert r.doctor()["runtime"] == "verified"
    with pytest.raises(FileNotFoundError):
        r.command()
    (r.path / "python.exe").write_text("changed")
    with pytest.raises(ValueError):
        r.install()
    with pytest.raises(ValueError):
        runtime.extract(blob, "bad", tmp_path)
