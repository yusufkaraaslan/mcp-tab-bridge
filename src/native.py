#!/usr/bin/python3 -I
"""Relay a small, closed set of operations from same-user clients to the extension."""

import fcntl
import json
import os
import secrets
import select
import socket
import struct
import sys
from pathlib import Path

EXTENSION = "zen-tab-bridge@zen-tab-bridge.local"
BASE = Path(__file__).resolve().parent
ADDRESS = BASE / "tab-bridge.sock"
ACTIONS = {"fill", "click", "select", "check", "uncheck", "hover"}
FIELDS = {
    "status": set(),
    "tabs": set(),
    "open_tab": {"url", "mode"},
    "close_tab": {"tab"},
    "read": {"tab", "offset", "text_offset"},
    "act": {"tab", "document_id", "ref", "action", "value"},
}


def validate(message):
    if not isinstance(message, dict) or not isinstance(message.get("op"), str):
        raise ValueError("Invalid request")
    op = message["op"]
    if op not in FIELDS or set(message) != FIELDS[op] | {"op"}:
        raise ValueError("Unknown request or unexpected field")
    for key, value in message.items():
        if key in ("offset", "text_offset"):
            if type(value) is not int or not 0 <= value <= 200000:
                raise ValueError("Invalid offset")
        elif not isinstance(value, str) or len(value) > (
            10000 if key == "value" else 4096 if key == "url" else 150
        ):
            raise ValueError("Invalid field")
    if op == "open_tab" and message["mode"] not in {"read", "control"}:
        raise ValueError("Invalid tab mode")
    if op == "act" and message["action"] not in ACTIONS:
        raise ValueError("Unsupported action")
    return message


def read_exact(length):
    data = sys.stdin.buffer.read(length)
    if len(data) != length:
        raise EOFError
    return data


def exchange(message):
    nonce = secrets.token_hex(12)
    data = json.dumps(dict(message, id=nonce)).encode()
    sys.stdout.buffer.write(struct.pack("=I", len(data)) + data)
    sys.stdout.buffer.flush()
    (size,) = struct.unpack("=I", read_exact(4))
    if size > 2_000_000:
        raise EOFError
    reply = json.loads(read_exact(size))
    if reply.get("id") != nonce:
        raise EOFError
    if "error" in reply:
        return {"error": str(reply["error"])[:350]}
    return {"result": reply["result"]}


def serve_client(peer):
    _, uid, _ = struct.unpack(
        "3i", peer.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12)
    )
    if uid != os.getuid():
        return
    peer.settimeout(4)
    with peer.makefile("rb") as stream:
        line = stream.readline(150000)
    if not line.endswith(b"\n"):
        return
    try:
        request = validate(json.loads(line))
    except (ValueError, TypeError, RecursionError):
        reply = {"error": "Invalid connector request."}
    else:
        reply = exchange(request)
    peer.sendall(json.dumps(reply, ensure_ascii=True).encode() + b"\n")


def main():
    if len(sys.argv) < 3 or sys.argv[2] != EXTENSION:
        raise SystemExit("Launch through Zen Tab Bridge.")
    os.umask(0o077)
    with (
        open(BASE / "tab-bridge.lock", "a") as lock,
        socket.socket(socket.AF_UNIX) as listener,
    ):
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        ADDRESS.unlink(missing_ok=True)
        listener.bind(str(ADDRESS))
        listener.listen(8)
        try:
            while True:
                available = select.select([listener, sys.stdin.buffer], [], [])[0]
                if sys.stdin.buffer in available:
                    break
                with listener.accept()[0] as peer:
                    try:
                        serve_client(peer)
                    except (BrokenPipeError, ConnectionResetError, TimeoutError):
                        pass
        finally:
            ADDRESS.unlink(missing_ok=True)


if __name__ == "__main__":
    try:
        main()
    except EOFError:
        pass
