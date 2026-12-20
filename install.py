#!/usr/bin/env python3
"""Install the local Zen MCP integration for the current Linux user only."""

import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
from pathlib import Path

import tomllib

APP = "app.zen_browser.zen"
ROOT = Path(__file__).resolve().parent
HOME = Path.home()
CODEX = Path(os.environ.get("CODEX_HOME", HOME / ".codex")).expanduser()
APPHOME = HOME / ".var/app" / APP
BASE = APPHOME / "data/zen-mcp"
CLIENT = HOME / ".local/share/zen-mcp"
MANIFEST = APPHOME / ".mozilla/native-messaging-hosts/org.zen_tab_bridge.host.json"
CONF = CODEX / "config.toml"
AGENTS = CODEX / "AGENTS.md"
NAME = "zen"
PERSIST = ".mozilla/native-messaging-hosts"


def get(p):
    return p.read_text() if p.exists() else ""


def write(p, text, mode=0o600):
    if p.is_symlink():
        raise SystemExit(f"Refusing to replace symlink {p}")
    if p.exists() and get(p) == text:
        return
    p.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", dir=p.parent, delete=False) as f:
        f.write(text)
    os.chmod(f.name, mode)
    os.replace(f.name, p)


def preflight():
    if os.getuid() == 0 or sys.platform != "linux":
        raise SystemExit("Run as a regular Linux user.")
    for command in ["flatpak", "codex"]:
        if not shutil.which(command):
            raise SystemExit("Install " + command + " first.")
    if len(os.fsencode(BASE / "tab-bridge.sock")) > 107:
        raise SystemExit("Home path is too long for the native socket.")
    subprocess.run(["flatpak", "info", APP], stdout=subprocess.DEVNULL, check=True)
    subprocess.run(
        [
            "flatpak",
            "run",
            "--command=/usr/bin/python3",
            APP,
            "-c",
            "import socket,fcntl,struct",
        ],
        check=True,
    )
    if MANIFEST.exists() and json.loads(get(MANIFEST)).get("path") != str(
        BASE / "native.py"
    ):
        raise SystemExit(
            "A different Zen Tab Bridge native host is installed. Leaving it unchanged."
        )
    servers = tomllib.loads(get(CONF)).get("mcp_servers", {})
    if NAME in servers and servers[NAME].get("args") != [str(CLIENT / "zen.py")]:
        raise SystemExit("A different zen server is registered. Leaving it unchanged.")
    for f in [AGENTS, CONF, CLIENT, BASE, MANIFEST]:
        if f.is_symlink():
            raise SystemExit(
                f"Shared config is symlinked. Inspect {f} before installation."
            )
    if (CODEX / "AGENTS.override.md").exists():
        print("Global AGENTS.override.md takes priority over AGENTS.md on this device.")


def interpreter():
    # Keep the bridge and its dependencies independent of system Python packages.
    CLIENT.mkdir(mode=0o700, parents=True, exist_ok=True)
    venv = CLIENT / "venv"
    python = venv / "bin/python"
    if venv.is_symlink():
        raise SystemExit("Refusing a symlinked Python environment.")
    if not python.exists():
        subprocess.run([sys.executable, "-I", "-m", "venv", str(venv)], check=True)
    options = [
        "--require-hashes",
        "--only-binary=:all:",
        "-r",
        str(ROOT / "requirements.txt"),
    ]
    if shutil.which("uv"):
        subprocess.run(
            ["uv", "pip", "install", "--python", str(python), *options], check=True
        )
    else:
        subprocess.run(
            [str(python), "-I", "-m", "pip", "install", *options], check=True
        )
    subprocess.run(
        [str(python), "-I", "-c", "from mcp.server.fastmcp import FastMCP"], check=True
    )
    return str(python)


def configure(cfg, python):
    data = tomllib.loads(cfg)
    server = data.get("mcp_servers", {}).get(NAME)
    if server is None:
        return (
            cfg
            + "\n[mcp_servers.zen]\ncommand = "
            + json.dumps(python)
            + "\nargs = ["
            + json.dumps(str(CLIENT / "zen.py"))
            + "]\n"
        )
    if server.get("args") != [str(CLIENT / "zen.py")]:
        raise SystemExit("A different zen server is registered.")
    if server.get("command") == python:
        return cfg
    # Only migrate the command of an existing, recognized bridge registration.
    lines = cfg.splitlines(keepends=True)
    active = False
    for i, line in enumerate(lines):
        if line.lstrip().startswith("["):
            active = line.split("#", 1)[0].strip() == "[mcp_servers.zen]"
        if active and line.partition("=")[0].strip() == "command":
            lines[i] = "command = " + json.dumps(python) + "\n"
            new = "".join(lines)
            server["command"] = python
            if tomllib.loads(new) == data:
                return new
            break
    raise SystemExit("Cannot safely update the existing zen command.")


def install():
    preflight()
    python = interpreter()
    BASE.mkdir(mode=0o700, parents=True, exist_ok=True)
    BASE.chmod(0o700)
    CLIENT.mkdir(mode=0o700, parents=True, exist_ok=True)
    write(CLIENT / "zen.py", (ROOT / "src/zen.py").read_text(), 0o700)
    write(BASE / "native.py", (ROOT / "src/native.py").read_text(), 0o700)
    manifest = dict(
        name="org.zen_tab_bridge.host",
        description="Zen background tab connector",
        type="stdio",
        path=str(BASE / "native.py"),
        allowed_extensions=["zen-tab-bridge@zen-tab-bridge.local"],
    )
    write(MANIFEST, json.dumps(manifest, indent=2) + "\n")
    subprocess.run(
        ["flatpak", "override", "--user", "--persist=" + PERSIST, APP], check=True
    )
    cfg = get(CONF)
    new = configure(cfg, python)
    tomllib.loads(new)
    write(CONF, new, stat.S_IMODE(CONF.stat().st_mode) if CONF.exists() else 0o600)
    old = get(AGENTS)
    start, end = "<!-- zen-mcp:start -->", "<!-- zen-mcp:end -->"
    guidance = get(ROOT / "guidance.md").strip()
    if start in old and end in old:
        updated = old[: old.index(start)] + guidance + old[old.index(end) + len(end) :]
    else:
        updated = old + ("\n\n" if old else "") + guidance + "\n"
    write(
        AGENTS,
        updated,
        stat.S_IMODE(AGENTS.stat().st_mode) if AGENTS.exists() else 0o600,
    )
    print(
        "Registered Zen. On first setup, quit and reopen Zen. Load Zen Tab Bridge 0.3.0. Start a new Codex session."
    )
    print("Check with", python, CLIENT / "zen.py", "status")


if __name__ == "__main__":
    install()
