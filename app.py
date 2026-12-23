import json
import os
from http.server import BaseHTTPRequestHandler, HTTPServer

from evaluate import evaluate
from service import ROOT, USERS, Store

PORT = int(os.getenv("PORT", "8000"))
HOSTS = {f"127.0.0.1:{PORT}", f"localhost:{PORT}"}


class Handler(BaseHTTPRequestHandler):
    def send(self, status, data, mime="application/json"):
        raw = data if isinstance(data, bytes) else json.dumps(data).encode()
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; frame-ancestors 'none'; base-uri 'none'",
        )
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        files = {
            "/": ("index.html", "text/html; charset=utf-8"),
            "/app.js": ("app.js", "text/javascript"),
            "/style.css": ("style.css", "text/css"),
        }
        if self.path not in files or self.headers.get("Host") not in HOSTS:
            return self.send(404, {})
        file, mime = files[self.path]
        self.send(200, (ROOT.parent / file).read_bytes(), mime)

    def do_POST(self):
        uid = self.headers.get("X-Caller")
        host = self.headers.get("Host")
        if (
            uid not in USERS
            or host not in HOSTS
            or self.headers.get("Origin", "http://" + host) != "http://" + host
            or self.headers.get_content_type() != "application/json"
        ):
            return self.send(403, {})
        try:
            size = int(self.headers["Content-Length"])
            if not 0 < size <= 16000:
                raise ValueError
            store.refresh()
            data = json.loads(self.rfile.read(size))
            if self.path == "/decision":
                store.decide(uid, **data)
            elif self.path == "/onboard":
                store.onboard(uid)
            elif self.path != "/view":
                return self.send(404, {})
            self.send(200, store.view(uid))
        except PermissionError:
            self.send(403, {})
        except (TypeError, KeyError, ValueError, AttributeError):
            self.send(400, {})
        except Exception:
            self.send(500, {})


if __name__ == "__main__":
    store = Store()
    if not store.score()["metrics"]:
        evaluate(store)
    print(f"Open http://127.0.0.1:{PORT}", flush=True)
    HTTPServer(("127.0.0.1", PORT), Handler).serve_forever()
