"""Install without pip, global PATH changes, or writing to the Wine prefix."""

import hashlib
import io
import os
import platform
import tempfile
import urllib.request
import zipfile
from dataclasses import dataclass
from pathlib import Path

from .domain import Row, private

ARTIFACTS = {
    "4acbed6dd1c744b0376e3b1cf57ce906f9dc9e95e68824584c8099a63025a3c3": "https://www.python.org/ftp/python/3.12.10/python-3.12.10-embed-amd64.zip",
    "08beddf13648eb95f8d867350f6a018a4be2e5ad54c8d8caed89ebca558b2818": "https://files.pythonhosted.org/packages/16/2e/86f24451c2d530c88daf997cb8d6ac622c1d40d19f5a031ed68a4b73a374/numpy-1.26.4-cp312-cp312-win_amd64.whl",
    "b94b1f8f52087ae36dfac5f352a96f5d04fe308704d9515f82cf5d1470bc31d4": "https://files.pythonhosted.org/packages/90/ed/525a69afbc050f5b19342a6ddada4f086e2aa9ef63b987bef5d723f29586/metatrader5-5.0.6231-cp312-cp312-win_amd64.whl",
}
BUILD = hashlib.sha256("".join(ARTIFACTS).encode()).hexdigest()[:16]


def directory(root: Path) -> Path:
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    private(root)
    return root


def manifest(path: Path) -> str:
    h = hashlib.sha256()
    for f in sorted(path.rglob("*")):
        if f.is_symlink():
            raise PermissionError("runtime_symlink")
        if f.is_file() and f.name != ".digest":
            h.update(f.relative_to(path).as_posix().encode() + b"\0")
            h.update(hashlib.file_digest(io.BytesIO(f.read_bytes()), "sha256").digest())
    return h.hexdigest()


def extract(data: bytes, expected: str, path: Path) -> None:
    if hashlib.sha256(data).hexdigest() != expected:
        raise ValueError("artifact_hash_mismatch")
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        z.extractall(path)


def windows(path: Path) -> str:
    return "Z:" + str(path.resolve()).replace("/", "\\")


@dataclass(frozen=True)
class Runtime:
    root: Path
    prefix: Path = Path.home() / "Library/Application Support/net.metaquotes.wine.metatrader5"
    app: Path = Path("/Applications/MetaTrader 5.app")

    @property
    def path(self) -> Path:
        return self.root / BUILD

    @property
    def wine(self) -> Path:
        folder = self.app / "Contents/SharedSupport/wine/bin"
        return next(
            (folder / k for k in ("wine64", "wine") if os.access(folder / k, os.X_OK)),
            folder / "wine",
        )

    @property
    def terminal(self) -> Path:
        return self.prefix / "drive_c/Program Files/MetaTrader 5/terminal64.exe"

    def verify(self) -> None:
        private(self.path)
        if (
            not (self.path / "python.exe").is_file()
            or manifest(self.path) != (self.path / ".digest").read_text()
        ):
            raise ValueError("runtime_damaged")

    def install(self) -> Path:
        directory(self.root)
        if not self.path.exists():
            with tempfile.TemporaryDirectory(dir=self.root) as tmp:
                stage = Path(tmp) / "stage"
                stage.mkdir(mode=0o700)
                for digest, url in ARTIFACTS.items():
                    with urllib.request.urlopen(url, timeout=45) as response:
                        extract(response.read(32 * 1024 * 1024), digest, stage)
                (stage / ".digest").write_text(manifest(stage))
                stage.rename(self.path)
        self.verify()
        return self.path

    def doctor(self) -> Row:
        try:
            self.verify()
        except (OSError, ValueError) as err:
            runtime = type(err).__name__
        else:
            runtime = "verified"
        return {
            "platform": platform.system(),
            "arch": platform.machine(),
            "wine": self.wine.is_file(),
            "prefix": self.prefix.is_dir(),
            "terminal": self.terminal.is_file(),
            "z_drive": (self.prefix / "dosdevices/z:").resolve() == Path("/"),
            "runtime": runtime,
            "windows_arch": "amd64",
            "translation_required": platform.machine() == "arm64",
        }

    def command(self) -> tuple[list[str], dict[str, str]]:
        self.verify()
        if not self.wine.is_file():
            raise FileNotFoundError("wine_missing")
        if not self.terminal.is_file():
            raise FileNotFoundError("terminal_missing")
        if (self.prefix / "dosdevices/z:").resolve() != Path("/"):
            raise ValueError("wine_z_drive_missing")
        env = {k: os.environ[k] for k in ("HOME", "USER", "TMPDIR", "LANG") if k in os.environ}
        env.update(
            WINEPREFIX=str(self.prefix),
            WINEDEBUG="err+all",
            WINEDLLOVERRIDES="mscoree=;winedbg.exe=d",
            DYLD_FALLBACK_LIBRARY_PATH=str(self.wine.parent.parent / "lib/external"),
            PATH="/usr/bin:/bin",
        )
        return [
            str(self.wine),
            windows(self.path / "python.exe"),
            "-I",
            "-B",
            "-u",
            windows(Path(__file__).with_name("worker.py")),
        ], env
