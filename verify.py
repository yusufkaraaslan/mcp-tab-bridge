"""Check the registered MCP server without opening or reading any page."""

import asyncio
import json
import os
from pathlib import Path

import tomllib
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


async def verify():
    home = Path(os.environ.get("CODEX_HOME", Path.home() / ".codex"))
    conf = tomllib.loads((home / "config.toml").read_text())["mcp_servers"]["zen"]
    expected = Path.home() / ".local/share/zen-mcp/zen.py"
    if conf.get("args") != [str(expected)]:
        raise SystemExit("Unexpected Zen command. Inspect the Codex config.")
    async with (
        stdio_client(
            StdioServerParameters(command=conf["command"], args=conf["args"])
        ) as (r, w),
        ClientSession(r, w) as session,
    ):
        await session.initialize()
        names = sorted(t.name for t in (await session.list_tools()).tools)
        print("MCP tools", names)
        assert names == [
            "act",
            "close_tab",
            "open_link",
            "open_tab",
            "read",
            "status",
            "tabs",
        ]
        response = await session.call_tool("status", {})
        if response.isError:
            raise ValueError(response.content[0].text)
        print(json.dumps(json.loads(response.content[0].text), indent=2))


if __name__ == "__main__":
    asyncio.run(verify())
