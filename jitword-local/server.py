#!/usr/bin/env python3
import argparse
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import os
from pathlib import Path
import socket
from urllib.parse import unquote


DIRECTORY = Path(__file__).resolve().parent
APP_ASSETS = {
    "/": "index.html",
    "/app.js": "app.js",
    "/styles.css": "styles.css",
    "/manifest.webmanifest": "manifest.webmanifest",
    "/icon-192.png": "icon-192.png",
    "/icon-512.png": "icon-512.png",
}
SDK_ASSETS = {
    "arco-vue-icon.min.js",
    "arco-vue.min.js",
    "arco.css",
    "echarts.min.js",
    "excel-viewer.html",
    "mind-elixir.js",
    "ppt-viewer.html",
    "px-editor.css",
    "px-editor.standalone.js",
    "vendor/exceljs.min.js",
    "vendor/vue-demi.iife.js",
    "vendor/vue-office-pptx.umd.js",
    "vue.global.prod.js",
}
CONTENT_POLICY = (
    "default-src 'self'; connect-src 'self' blob: data:; "
    "script-src 'self' blob:; style-src 'self' 'unsafe-inline' data:; "
    "img-src 'self' data: blob:; font-src 'self' data:; media-src 'self' blob: data:; "
    "worker-src 'self' blob:; frame-src 'self' blob:; "
    "frame-ancestors 'self'; object-src 'none'; base-uri 'none'; form-action 'none'"
)


class AppHandler(SimpleHTTPRequestHandler):
    extensions_map = {**SimpleHTTPRequestHandler.extensions_map, ".webmanifest": "application/manifest+json"}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=DIRECTORY, **kwargs)

    def send_head(self):
        expected_host = f"127.0.0.1:{self.server.server_port}"
        if self.headers.get_all("Host") != [expected_host]:
            self.send_error(400, "Use the local loopback address")
            return None
        path = unquote(self.path.partition("?")[0])
        if path in APP_ASSETS:
            self.path = "/web/" + APP_ASSETS[path]
        elif path.startswith("/cdn/") and path[5:] in SDK_ASSETS:
            self.path = path
        else:
            self.send_error(404)
            return None
        return super().send_head()

    def end_headers(self):
        policy = CONTENT_POLICY
        if self.path in ("/cdn/excel-viewer.html", "/cdn/ppt-viewer.html"):
            policy = policy.replace("script-src 'self'", "script-src 'self' 'unsafe-inline'")
        self.send_header("Content-Security-Policy", policy)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Cache-Control", "no-cache")
        super().end_headers()

    def log_request(self, code="-", size="-"):
        if str(code).startswith(("4", "5")):
            super().log_request(code, size)


def main():
    parser = argparse.ArgumentParser(description="Serve JitWord on loopback")
    parser.add_argument("--port", type=int, default=1234)
    args = parser.parse_args()
    with ThreadingHTTPServer(("127.0.0.1", args.port), AppHandler) as server:
        print(f"http://127.0.0.1:{server.server_port}", flush=True)
        notify_socket = os.getenv("NOTIFY_SOCKET")
        if notify_socket:
            if notify_socket.startswith("@"):
                notify_socket = "\0" + notify_socket[1:]
            with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as notifier:
                notifier.sendto(b"READY=1", notify_socket)
        server.serve_forever()


if __name__ == "__main__":
    main()
