import json
import os
import socket
import urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer

BACKEND_URL = os.environ.get("BACKEND_URL", "http://backend:8080/api")


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/healthz":
            self.reply(200, "text/plain", "ok")
            return
        try:
            with urllib.request.urlopen(BACKEND_URL, timeout=2) as response:
                data = json.load(response)
            backend_part = (
                f"<p>Backend says: <b>{data['message']}</b></p>"
                f"<p>Answered by backend pod: <b>{data['pod']}</b></p>"
            )
        except Exception as error:
            backend_part = f"<p style='color:red'>Could not reach the backend: {error}</p>"
        page = (
            "<html><head><title>Ron's Shop</title></head><body>"
            "<h1>Ron's Shop</h1>"
            f"<p>Served by frontend pod: <b>{socket.gethostname()}</b></p>"
            f"{backend_part}"
            "</body></html>"
        )
        self.reply(200, "text/html", page)

    def reply(self, code, content_type, body):
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.end_headers()
        self.wfile.write(body.encode())


print("Frontend listening on port 8080, backend at " + BACKEND_URL)
HTTPServer(("", 8080), Handler).serve_forever()
