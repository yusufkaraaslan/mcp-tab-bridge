"""Check only a new agent-created tab in the installed Zen bridge."""

import argparse
import asyncio
import json
import os
import secrets
import tomllib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from time import monotonic

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


async def check(call):
    nonce = secrets.token_hex(6)
    html = f"""<!doctype html><meta charset="utf-8"><title>Zen Tab Bridge local check</title>
    <h1>Agent test {nonce}</h1>
    <label>Test field <input id="field" autocomplete="off"></label>
    <button id="check">Run check</button><output id="result"></output>
    <script>document.querySelector('#check').onclick=()=>{{
      document.querySelector('#result').textContent='Verified '+document.querySelector('#field').value;
    }}</script>""".encode()

    class Page(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            if self.headers.get("Host") != origin[7:] or self.path != "/" + nonce:
                self.send_error(404)
                return
            self.send_response(200)
            self.send_header("Content-Type", "text/html;charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header(
                "Content-Security-Policy",
                "default-src 'none'; script-src 'unsafe-inline'; frame-ancestors 'none'; form-action 'none'",
            )
            self.end_headers()
            self.wfile.write(html)

    with ThreadingHTTPServer(("127.0.0.1", 0), Page) as server:
        origin = f"http://127.0.0.1:{server.server_port}"
        Thread(target=server.serve_forever, daemon=True).start()
        try:
            opened = await call("open_tab", url=origin + "/" + nonce, mode="control")
            if not opened.get("agent_created") or opened["origin"] != origin:
                raise ValueError("Unexpected tab")
            tab = opened["tab"]
            try:
                for action, label, value in [
                    ("fill", "Test field", "Zen " + nonce),
                    ("click", "Run check", ""),
                ]:
                    page = await call("read", tab=tab)
                    if (
                        page["origin"] != origin
                        or "Agent test " + nonce not in page["text"]
                    ):
                        raise ValueError("Unexpected page")
                    (target,) = [c for c in page["controls"] if c["label"] == label]
                    await call(
                        "act",
                        tab=tab,
                        document_id=page["document_id"],
                        ref=target["ref"],
                        action=action,
                        value=value,
                    )
                page = await call("read", tab=tab)
                if (
                    page["origin"] != origin
                    or "Verified Zen " + nonce not in page["text"]
                ):
                    raise ValueError("Verification failed")
                print("PASS open, read, fill, click, verify", nonce)
            finally:
                cleanup = await call("close_tab", tab=tab)
            if any(t["tab"] == tab for t in (await call("tabs"))["tabs"]):
                raise ValueError("Tab still shared")
            if cleanup.get("deferred"):
                print("PASS access ended. Switch away from Zen for deferred cleanup.")
            elif cleanup.get("closed"):
                print("PASS closed only the new test tab")
            else:
                raise ValueError("The test tab was retained")
        finally:
            server.shutdown()


async def run(wait):
    home = Path(os.environ.get("CODEX_HOME", Path.home() / ".codex"))
    conf = tomllib.loads((home / "config.toml").read_text())["mcp_servers"]["zen"]
    if conf.get("args") != [str(Path.home() / ".local/share/zen-mcp/zen.py")]:
        raise SystemExit("Unexpected Zen MCP configuration.")
    params = StdioServerParameters(command=conf["command"], args=conf["args"])
    async with stdio_client(params) as (r, w), ClientSession(r, w) as session:
        await session.initialize()

        async def call(name, **args):
            result = await session.call_tool(name, args)
            if result.isError:
                raise RuntimeError(result.content[0].text[:250])
            return json.loads(result.content[0].text)

        deadline = monotonic() + wait
        while True:
            info = await call("status")
            if info.get("connected") and info.get("version") == "0.3.0":
                break
            if monotonic() >= deadline:
                raise SystemExit("Load Zen Tab Bridge 0.3.0 in Zen first.")
            await asyncio.sleep(1)
        print("Zen Tab Bridge", info["version"])
        await call("tabs")
        if not info["background_enabled"]:
            raise SystemExit("Background access is paused.")
        await check(call)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--wait", type=int, default=0, help="Seconds to wait for the new add-on"
    )
    asyncio.run(run(parser.parse_args().wait))
