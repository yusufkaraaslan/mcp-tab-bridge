"""Deterministic unsigned package for Mozilla review. Only browser runtime files belong here."""

import hashlib
import json
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXT = ROOT / "extension"
FILES = (
    "background.js",
    "icon.svg",
    "manifest.json",
    "page.js",
    "popup.css",
    "popup.html",
    "popup.js",
)


def build():
    version = json.loads((EXT / "manifest.json").read_text())["version"]
    out = ROOT / "dist" / f"mcp-tab-bridge-{version}-unsigned.zip"
    out.parent.mkdir(exist_ok=True)
    if {p.name for p in EXT.iterdir()} != set(FILES):
        raise ValueError("Unexpected extension files")
    with zipfile.ZipFile(out, "w") as archive:
        for name in FILES:
            if (EXT / name).is_symlink():
                raise ValueError("Symlinks are not packaged")
            info = zipfile.ZipInfo(name)
            info.external_attr = 0o100644 << 16
            archive.writestr(
                info,
                (EXT / name).read_bytes(),
                compress_type=zipfile.ZIP_DEFLATED,
                compresslevel=9,
            )
    print(hashlib.sha256(out.read_bytes()).hexdigest(), out.name)
    return out


if __name__ == "__main__":
    build()
