import asyncio
import json
import os
import runpy
import shutil
import subprocess
import sys
import time

from bridge import host_dir
from fixture import fixture
from keys import send
from probe import Driver, lab


def main(d):
    home = lab / "home"
    base = host_dir(home, os.environ.get("BRIDGE_BROWSER", "zen"))
    shutil.copytree("../../src", base)
    manifest = home / ".mozilla/native-messaging-hosts"
    manifest.mkdir(exist_ok=True, parents=True)
    (manifest / "org.zen_tab_bridge.host.json").write_text(
        json.dumps(
            dict(
                name="org.zen_tab_bridge.host",
                path=str(base / "native.py"),
                description="MCP Tab Bridge",
                type="stdio",
                allowed_extensions=["zen-tab-bridge@zen-tab-bridge.local"],
            )
        )
    )
    shutil.copy("../../dist/mcp-tab-bridge-0.4.0-unsigned.zip", lab / "test.xpi")
    print(
        d.call(
            "webExtension.install",
            extensionData={"type": "path", "path": str(lab / "test.xpi")},
        )
    )
    s, url = fixture()
    if os.environ.get("FOCUS_TEST") == "1":
        main = d.tree()[0]["context"]
        d.go(main, url + "/main")
        time.sleep(0.5)
        try:
            asyncio.run(test(d, base, None, main, url))
        finally:
            s.shutdown()
        return
    main = d.call(
        "browsingContext.create", type="tab", referenceContext=d.tree()[0]["context"]
    )["context"]
    d.go(main, url + "/main")
    d.call("browsingContext.activate", context=main)
    time.sleep(0.5)
    send(56, 38)
    little = d.tree()[-1]["context"]
    try:
        d.go(little, url + "/little")
    except Exception as e:
        if "NS_BINDING_ABORTED" not in str(e):
            raise
    time.sleep(0.9)
    little = next(t["context"] for t in d.tree() if t["url"] == url + "/little")
    print("little", d.read(little, "document.body.innerText"))
    asyncio.run(test(d, base, little, main, url))
    s.shutdown()


async def test(d, base, little, main, url):
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    params = StdioServerParameters(
        command=os.environ.get("ZEN_TEST_PYTHON", sys.executable),
        args=[
            str(base / "bridge.py"),
            "--browser",
            os.environ.get("BRIDGE_BROWSER", "zen"),
        ],
        env={"HOME": str(lab / "home")},
    )
    async with stdio_client(params) as (r, w), ClientSession(r, w) as client:
        await client.initialize()
        print("tools", [t.name for t in (await client.list_tools()).tools])

        async def call(tool, fail=False, **args):
            result = await client.call_tool(tool, args)
            assert bool(result.isError) == fail, result
            if fail:
                return
            return json.loads(result.content[0].text)

        state = await call("status")
        assert state["browser"] == os.environ.get("BRIDGE_BROWSER", "zen")
        assert state["background_enabled"]
        assert (await call("tabs"))["tabs"] == []
        if little is None:
            from focus import check_focus

            await check_focus(d, main, url, call)
            if state["browser"] == "firefox":
                await runpy.run_path("../../smoke.py")["check"](call)
            return

        await runpy.run_path("../../smoke.py")["check"](call)
        await call("read", fail=True, tab="1")
        await call("close_tab", fail=True, tab="1")
        await call("open_tab", fail=True, url="about:config")
        env = {
            **os.environ,
            "GDK_BACKEND": "wayland",
            "WAYLAND_DISPLAY": os.environ["TEST_DISPLAY"],
            "GTK_A11Y": "none",
            "GTK_IM_MODULE": "simple",
            "GSK_RENDERER": "cairo",
        }
        with subprocess.Popen([sys.executable, "foreground.py"], env=env) as app:
            try:
                log = lab / "foreground.json"
                for _ in range(80):
                    if log.exists():
                        break
                    await asyncio.sleep(0.1)
                await asyncio.sleep(0.75)
                send(30)
                owned = await call("open_tab", url=url + "/automatic", mode="control")
                t = owned["tab"]
                page = await call("read", tab=t)
                assert "Demo account verified" in page["text"]
                assert "do-not-export" not in json.dumps(page)
                await call(
                    "act",
                    tab=t,
                    document_id=page["document_id"],
                    ref=page["controls"][0]["ref"],
                    action="fill",
                    value="Agent draft",
                )
                page = await call("read", tab=t)
                await call(
                    "act",
                    tab=t,
                    document_id=page["document_id"],
                    ref=page["controls"][1]["ref"],
                    action="click",
                )
                assert "Saved Agent draft" in (await call("read", tab=t))["text"]
                ctx = next(
                    c["context"] for c in d.tree() if c["url"] == url + "/automatic"
                )
                d.go(ctx, url + "/next")
                await call(
                    "act",
                    fail=True,
                    tab=t,
                    document_id=page["document_id"],
                    ref=page["controls"][1]["ref"],
                    action="click",
                )
                assert "Page /next" in (await call("read", tab=t))["text"]
                await call("close_tab", tab=t)
                send(48)
                events = json.loads(log.read_text())
                assert events[-1] == [True, "ab"] and all(x[0] for x in events), events
                print(
                    "PASS automatic signed-in mock session, fill, click, navigation, close, GTK focus",
                    events,
                )
            finally:
                app.terminate()
        log.unlink(missing_ok=True)
        takeover = await call("open_tab", url=url + "/takeover")
        await call("read", tab=takeover["tab"])
        ctx = next(c["context"] for c in d.tree() if c["url"] == url + "/takeover")
        d.call("browsingContext.activate", context=ctx)
        await asyncio.sleep(0.4)
        await call("read", fail=True, tab=takeover["tab"])
        await call("close_tab", fail=True, tab=takeover["tab"])
        assert d.read(ctx, "location.pathname") == "/takeover"
        print("PASS selecting a tab revokes access and prevents agent close")
        d.call("browsingContext.activate", context=little)
        await asyncio.sleep(0.5)
        owned = await call("open_tab", url=url + "/owned")
        assert owned["mode"] == "read" and owned["agent_created"]
        assert "Demo account verified" in (await call("read", tab=owned["tab"]))["text"]
        assert len((await call("tabs"))["tabs"]) == 1
        await call("close_tab", tab=owned["tab"])
        assert (await call("tabs"))["tabs"] == []
        print(
            "PASS background tab opened and closed with no user action, existing tabs excluded"
        )
        send(29, 42, 66)  # Ctrl+Shift+F8
        info = await call("status")
        print("Status", info)
        assert info["approved_count"] == 1
        tabs = (await call("tabs"))["tabs"]
        assert len(tabs) == 1 and tabs[0]["mode"] == "read"
        old = tabs[0]["tab"]
        page = await call("read", tab=old)
        assert "do-not-export" not in json.dumps(page)
        await call(
            "act",
            fail=True,
            tab=old,
            document_id=page["document_id"],
            ref=page["controls"][1]["ref"],
            action="click",
        )
        assert not d.read(little, "result.innerText")
        send(29, 42, 67)  # Ctrl+Shift+F9
        assert not (await call("status"))["background_enabled"]
        await call("open_tab", fail=True, url=url + "/paused")
        print("PASS read-only restriction and stop all")
        import keys

        keys.key.click(942, 80)
        keys.key.click(802, 169)
        if os.environ.get("CAPTURE"):
            from capture import capture

            capture("../../dist/share.png")
        keys.key.click(800, 312)
        if os.environ.get("CAPTURE"):
            capture("../../dist/active.png")
        send(1)
        print("Status", await call("status"))
        tabs = (await call("tabs"))["tabs"]
        assert len(tabs) == 1 and tabs[0]["mode"] == "control", tabs
        await call("read", tab=old, fail=True)
        tab = tabs[0]["tab"]
        await call("close_tab", tab=tab, fail=True)
        page = await call("read", tab=tab)
        print("PASS one manually approved tab with shared mock login", page["text"])
        assert "Demo account verified" in page["text"]
        assert [x["type"] for x in page["controls"]] == ["text", "submit"]
        args = dict(tab=tab, document_id=page["document_id"])
        await call("act", fail=True, **args, ref="ref=e9999", action="click")
        print("PASS unknown controls denied and password field absent")
        d.call("browsingContext.activate", context=main)
        time.sleep(0.7)
        with subprocess.Popen([sys.executable, "foreground.py"], env=env) as app:
            try:
                for _ in range(80):
                    if (lab / "foreground.json").exists():
                        break
                    await asyncio.sleep(0.1)
                await asyncio.sleep(0.75)
                send(30)
                print("foreground", (lab / "foreground.json").read_text())
                assert not d.read(little, "document.hasFocus()")
                await call(
                    "act",
                    **args,
                    ref=page["controls"][0]["ref"],
                    action="fill",
                    value="Background test",
                )
                await call(
                    "act",
                    fail=True,
                    **args,
                    ref=page["controls"][1]["ref"],
                    action="click",
                )
                updated = await call("read", tab=tab)
                assert "Editing Background test" in updated["text"]
                await call(
                    "act",
                    tab=tab,
                    document_id=updated["document_id"],
                    ref=updated["controls"][1]["ref"],
                    action="click",
                )
                result = await call("read", tab=tab)
                assert "Saved Background test" in result["text"]
                send(48)
                log = json.loads((lab / "foreground.json").read_text())
                assert log[-1] == [True, "ab"] and all(x[0] for x in log)
                print("PASS background typing and click, GTK retained focus", log)
            finally:
                app.terminate()
        d.go(little, url + "/changed")
        await asyncio.sleep(0.4)
        await call("read", tab=tab, fail=True)
        print("PASS expired handle rejected after path change")
        assert not (await call("status"))["background_enabled"]
        print("PASS navigation revoked access")


d = Driver()
try:
    main(d)
finally:
    d.close()
