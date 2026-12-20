#!/usr/bin/env python3
"""Install the MCP Tab Bridge for Zen or Firefox for the current Linux user only."""

import argparse
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
from pathlib import Path

import tomllib

from src.bridge import APPS, LABELS, host_dir
from src.native import EXTENSION

ROOT = Path(__file__).resolve().parent
HOME = Path.home()
CODEX = Path(os.environ.get("CODEX_HOME", HOME / ".codex")).expanduser()
CLIENT = HOME / ".local/share/mcp-tab-bridge"
CONF = CODEX / "config.toml"
AGENTS = CODEX / "AGENTS.md"
HOST = "org.zen_tab_bridge.host"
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


def manifest_path(browser):
    return HOME / ".var/app" / APPS[browser] / PERSIST / (HOST + ".json")


def preflight(browser):
    app = APPS[browser]
    base = host_dir(HOME, browser)
    manifest = manifest_path(browser)
    if os.getuid() == 0 or sys.platform != "linux":
        raise SystemExit("Run as a regular Linux user.")
    for command in ["flatpak", "codex"]:
        if not shutil.which(command):
            raise SystemExit("Install " + command + " first.")
    if len(os.fsencode(base / "tab-bridge.sock")) > 107:
        raise SystemExit("Home path is too long for the native socket.")
    subprocess.run(["flatpak", "info", app], stdout=subprocess.DEVNULL, check=True)
    subprocess.run(
        [
            "flatpak",
            "run",
            "--command=/usr/bin/python3",
            app,
            "-c",
            "import socket,fcntl,struct",
        ],
        check=True,
    )
    if manifest.exists() and json.loads(get(manifest)).get("path") != str(
        base / "native.py"
    ):
        raise SystemExit(
            "A different MCP Tab Bridge native host is installed. Leaving it unchanged."
        )
    for f in [
        AGENTS,
        CONF,
        CLIENT,
        CLIENT / "bridge.py",
        base,
        base / "native.py",
        manifest,
    ]:
        if f.is_symlink():
            raise SystemExit(
                f"Shared config is symlinked. Inspect {f} before installation."
            )
    if (CODEX / "AGENTS.override.md").exists():
        print("Global AGENTS.override.md takes priority over AGENTS.md on this device.")


def ensure_interpreter():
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


def client_args(browser):
    return [str(CLIENT / "bridge.py"), "--browser", browser]


def recognized(server, browser):
    args = server.get("args")
    return args == client_args(browser) or (
        browser == "zen" and args == [str(HOME / ".local/share/zen-mcp/zen.py")]
    )


def configure(cfg, python, browser="zen"):
    data = tomllib.loads(cfg)
    server = data.get("mcp_servers", {}).get(browser)
    header = f"[mcp_servers.{browser}]"
    fields = {"command": python, "args": client_args(browser)}
    if server is None:
        return (
            cfg
            + "\n"
            + header
            + "\n"
            + "".join(f"{k} = {json.dumps(v)}\n" for k, v in fields.items())
        )
    if not recognized(server, browser):
        raise SystemExit(
            f"A different {browser} server is registered. Leaving it unchanged."
        )
    if all(server.get(k) == v for k, v in fields.items()):
        return cfg
    # Only change the command and arguments of a recognized registration.
    lines = cfg.splitlines(keepends=True)
    active = False
    for i, line in enumerate(lines):
        if line.lstrip().startswith("["):
            active = line.split("#", 1)[0].strip() == header
        key = line.partition("=")[0].strip()
        if active and key in fields:
            lines[i] = f"{key} = {json.dumps(fields[key])}\n"
    new = "".join(lines)
    server.update(fields)
    if tomllib.loads(new) != data:
        raise SystemExit(f"Cannot safely update the existing {browser} configuration.")
    return new


def install_host(browser):
    base = host_dir(HOME, browser)
    base.mkdir(mode=0o700, parents=True, exist_ok=True)
    base.chmod(0o700)
    write(base / "native.py", (ROOT / "src/native.py").read_text(), 0o700)
    manifest = dict(
        name=HOST,
        description=f"MCP Tab Bridge for {LABELS[browser]}",
        type="stdio",
        path=str(base / "native.py"),
        allowed_extensions=[EXTENSION],
    )
    write(manifest_path(browser), json.dumps(manifest, indent=2) + "\n")
    subprocess.run(
        ["flatpak", "override", "--user", "--persist=" + PERSIST, APPS[browser]],
        check=True,
    )


def install(browser="zen"):
    targets = list(APPS) if browser == "both" else [browser]
    cfg = get(CONF)
    python = str(CLIENT / "venv/bin/python")
    for name in targets:
        preflight(name)
        cfg = configure(cfg, python, name)
    servers = tomllib.loads(cfg)["mcp_servers"]
    ensure_interpreter()
    write(CLIENT / "bridge.py", (ROOT / "src/bridge.py").read_text(), 0o700)
    for name in targets:
        install_host(name)
    write(CONF, cfg, stat.S_IMODE(CONF.stat().st_mode) if CONF.exists() else 0o600)
    old = get(AGENTS)
    start, end = "<!-- zen-mcp:start -->", "<!-- zen-mcp:end -->"
    default = "zen" if recognized(servers.get("zen", {}), "zen") else "firefox"
    guidance = (
        (ROOT / "guidance.md")
        .read_text()
        .strip()
        .format(
            label=LABELS[default],
            server=default,
            visible_links=" Prefer a Little Zen window for visible links."
            if default == "zen"
            else "",
        )
    )
    if start in old and end in old:
        updated = old[: old.index(start)] + guidance + old[old.index(end) + len(end) :]
    else:
        updated = old + ("\n\n" if old else "") + guidance + "\n"
    write(
        AGENTS,
        updated,
        stat.S_IMODE(AGENTS.stat().st_mode) if AGENTS.exists() else 0o600,
    )
    for name in targets:
        print(
            f"Registered {LABELS[name]}. On first setup, restart the browser and load MCP Tab Bridge 0.4.0."
        )
        print("Check with", python, *client_args(name), "status")
    print("Start a new Codex session.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--browser", choices=[*APPS, "both"], default="zen")
    install(parser.parse_args().browser)
