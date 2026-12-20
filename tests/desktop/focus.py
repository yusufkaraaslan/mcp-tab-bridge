"""Check foreground typing and actual cleanup with real desktop focus events."""

import asyncio
import json
import os
import subprocess
import sys

import keys
from keys import send
from probe import lab


async def check_focus(d, main, url, call):
    env = dict(
        os.environ,
        GDK_BACKEND="wayland",
        WAYLAND_DISPLAY=os.environ["TEST_DISPLAY"],
        GTK_A11Y="none",
        GTK_IM_MODULE="simple",
        GSK_RENDERER="cairo",
    )
    log = lab / "foreground.json"
    with subprocess.Popen([sys.executable, "foreground.py"], env=env) as other:
        try:
            await asyncio.sleep(1.5)
            send(30)
            assert json.loads(log.read_text())[-1] == [True, "a"]
        finally:
            other.terminate()
    await asyncio.sleep(1)
    d.read(
        main,
        "document.querySelector('#draft').style.cssText='position:fixed;inset:0;width:100vw;height:100vh;z-index:10';true",
    )
    send(1)
    keys.key.click(610, 390)
    d.read(
        main,
        "window.events=[];document.querySelector('#draft').value='';document.querySelector('#draft').focus();true",
    )
    send(30)
    value = "document.querySelector('#draft').value"
    assert d.read(main, value) == "a"
    tab = (await call("open_tab", url=url + "/draft", mode="control"))["tab"]
    page = await call("read", tab=tab)
    assert "Demo account verified" in page["text"]
    await call(
        "act",
        tab=tab,
        document_id=page["document_id"],
        ref=page["controls"][0]["ref"],
        action="fill",
        value="Agent text",
    )
    assert "Editing Agent text" in (await call("read", tab=tab))["text"]
    send(48)
    result = await call("close_tab", tab=tab)
    assert result["deferred"] and not result["closed"], result
    await call("read", fail=True, tab=tab)
    assert not (await call("tabs"))["tabs"]
    await asyncio.sleep(0.65)
    send(46)
    send(32)
    assert d.read(main, value) == "abcd"
    assert d.read(main, "JSON.stringify(window.events)") == "[]"
    assert (await call("status"))["pending_closes"] == 1
    assert len(d.tree()) == 2
    log.unlink(missing_ok=True)
    with subprocess.Popen([sys.executable, "foreground.py"], env=env) as other:
        try:
            await asyncio.sleep(1.5)
            send(18)
            send(33)
            states = json.loads(log.read_text())
            assert all(s[0] for s in states) and states[-1][1] == "ef", states
            assert (await call("status"))["pending_closes"] == 0
            assert len(d.tree()) == 1 and d.tree()[0]["context"] == main
            print(
                "PASS immediate revocation, no lost keystrokes or blur, automatic close on focus loss"
            )
        finally:
            other.terminate()
