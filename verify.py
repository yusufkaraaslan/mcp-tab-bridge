"""Check the registered MCP server without opening or reading any page."""

import argparse
import asyncio
import json

import tomllib
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from install import APPS, CLIENT, CONF, client_args


def params_for(browser):
    conf = tomllib.loads(CONF.read_text())["mcp_servers"].get(browser, {})
    expected = str(CLIENT / "venv/bin/python")
    if conf.get("args") != client_args(browser) or conf.get("command") != expected:
        raise SystemExit(
            f"Missing or unexpected {browser} command. Inspect the Codex config."
        )
    return StdioServerParameters(command=expected, args=client_args(browser))


async def verify(browser):
    async with (
        stdio_client(params_for(browser)) as (r, w),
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
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--browser", choices=APPS, default="zen")
    asyncio.run(verify(parser.parse_args().browser))
