from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from secrets import token_hex
from threading import Thread


def fixture():
    cookie = "demo=" + token_hex(16)

    class Page(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            self.send_response(200)
            self.send_header("Content-type", "text/html;charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            if self.path == "/main":
                self.send_header(
                    "Set-Cookie", cookie + "; Path=/; HttpOnly; SameSite=Lax"
                )
            self.end_headers()
            status = (
                "Demo account verified"
                if self.headers.get("Cookie") == cookie
                else "Guest"
            )
            self.wfile.write(
                f"""<!doctype html><title>{self.path}</title><h1>{status}</h1>
              <p>Page {self.path}</p><input id="draft" value="do-not-export"><span hidden>do-not-export</span><button id="save">Save draft</button>
              <div id="result"></div><input type=password id="secret">
              <script>
              window.events=[];
              for (const event of ['blur','focus','visibilitychange']) addEventListener(event,()=>events.push(event));
              const box=document.querySelector('#draft');
              box.oninput=()=>document.querySelector('#result').innerText='Editing '+box.value;
              document.querySelector('#save').onclick=()=>document.querySelector('#result').innerText='Saved '+box.value;
              </script>""".encode()
            )

    server = ThreadingHTTPServer(("127.0.0.1", 0), Page)
    Thread(target=server.serve_forever, daemon=True).start()
    return server, "http://127.0.0.1:" + str(server.server_port)
