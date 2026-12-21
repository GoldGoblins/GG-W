"""Install the optional Logiklabb browser assets. No model execution here."""
import base64
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tarfile
import tempfile

ROOT = Path(__file__).resolve().parents[1]
DEPS = json.loads((ROOT / "config/dependencies.json").read_text("utf-8"))["logiklabb_language"]
MEMBERS = {"index.js": "package/esm/index.js", "wllama.wasm": "package/esm/wasm/wllama.wasm"}


def download(url, target):
    # No provider client, credentials, install scripts or arbitrary archive extraction.
    subprocess.run(["curl", "--disable", "--fail", "--silent", "--location", "--proto", "=https",
                    "--retry", "2", "--connect-timeout", "20", "--max-time", "900",
                    "--output", str(target), url], check=True)


def verify(path, digest, size=None):
    if path.is_symlink() or not path.is_file() or size is not None and path.stat().st_size != size:
        raise ValueError(f"Unexpected asset or size for {path.name}")
    with path.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != digest:
            raise ValueError(f"Integrity check failed for {path.name}")


def install():
    folder = ROOT / ".runtime" / "logiklabb-language"
    if folder.resolve() != folder:
        raise ValueError("Unexpected runtime directory")
    folder.mkdir(parents=True, exist_ok=True)
    name = DEPS["model"]
    expected = {**DEPS["wasmFiles"], name: DEPS["digest"]}
    missing = []
    for asset, digest in expected.items():
        path = folder / asset
        if path.exists() or path.is_symlink():
            verify(path, digest, DEPS["size"] if asset == name else None)
        else:
            missing.append(asset)
    if not missing:
        return
    required = (DEPS["size"] if name in missing else 0) + 64 * 1024**2
    if shutil.disk_usage(folder).free < required:
        raise OSError("Insufficient space for Logiklabb language assets")
    with tempfile.TemporaryDirectory(dir=folder, prefix="install-") as tmp:
        stage = Path(tmp)
        if any(asset in MEMBERS for asset in missing):
            bundle = stage / "wllama.tgz"
            download(DEPS["archive"], bundle)
            with bundle.open("rb") as stream:
                checksum = hashlib.file_digest(stream, "sha512").digest()
            if "sha512-" + base64.b64encode(checksum).decode() != DEPS["integrity"]:
                raise ValueError("Invalid wllama archive")
            with tarfile.open(bundle, "r:gz") as tgz:
                for asset, member in MEMBERS.items():
                    if asset in missing:
                        with tgz.extractfile(member) as source, (stage / asset).open("xb") as dest:
                            shutil.copyfileobj(source, dest)
        if name in missing:
            download(f"{DEPS['source']}/resolve/{DEPS['rev']}/{name}", stage / name)
        for asset in missing:
            verify(stage / asset, expected[asset], DEPS["size"] if asset == name else None)
        for asset in missing:
            (stage / asset).rename(folder / asset)


if __name__ == "__main__":
    install()
    print("Logiklabb language assets verified.")
