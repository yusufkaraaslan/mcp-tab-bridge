import json
import os
import pathlib

from websockets.sync.client import connect

lab = pathlib.Path(os.environ["LAB"])


class Driver:
    def __init__(self):
        cfg = json.loads((lab / "profile/WebDriverBiDiServer.json").read_text())
        self.w = connect(
            "ws://127.0.0.1:%d/session" % cfg["ws_port"], proxy=None, max_size=12000000
        )
        self.i = 0
        self.call("session.new", capabilities={})

    def call(self, method, **p):
        self.i += 1
        self.w.send(json.dumps(dict(id=self.i, method=method, params=p)))
        while True:
            r = json.loads(self.w.recv(timeout=12))
            if r.get("id") == self.i:
                break
        if r["type"] != "success":
            raise Exception(str(r)[:800])
        return r["result"]

    def tree(self):
        return self.call("browsingContext.getTree", maxDepth=0)["contexts"]

    def read(self, c, e):
        r = self.call(
            "script.evaluate", expression=e, target=dict(context=c), awaitPromise=True
        )
        if r["type"] != "success":
            raise Exception(str(r)[:500])
        return r["result"].get("value")

    def states(self):
        return [
            (
                c["context"],
                c["clientWindow"],
                c["url"][:65],
                self.read(
                    c["context"],
                    "JSON.stringify([document.hasFocus(),document.visibilityState,innerWidth,innerHeight])",
                ),
            )
            for c in self.tree()
        ]

    def go(self, c, url):
        return self.call(
            "browsingContext.navigate", context=c, url=url, wait="complete"
        )

    def close(self):
        from websockets.exceptions import ConnectionClosedOK

        try:
            self.call("browser.close")
        except ConnectionClosedOK:
            pass
        finally:
            self.w.close()
