#!/usr/bin/env python3
"""Preview the landing page on this computer the way Cloudflare serves it: files from ../landing, and landing/404.html
(with a 404 status) for any address that doesn't exist, like `not_found_handling: "404-page"` in wrangler.jsonc.

  python3 deploy/preview.py [port]          (default 8792; open http://localhost:8792)
"""
import http.server
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent / "landing"


class Handler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(ROOT), **kwargs)

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")   # a local preview: always the files as they are now, never a cached copy
        super().end_headers()

    def send_error(self, code, message=None, explain=None):
        page = ROOT / "404.html"
        if code == 404 and page.exists():
            body = page.read_bytes()
            self.send_response(404)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)
            return
        super().send_error(code, message, explain)


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8792
    with http.server.ThreadingHTTPServer(("127.0.0.1", port), Handler) as httpd:
        print(f"Landing page preview: http://localhost:{port}  (unknown addresses show 404.html)", flush=True)
        httpd.serve_forever()
