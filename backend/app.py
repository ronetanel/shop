import json
import os
import socket
from http.server import BaseHTTPRequestHandler, HTTPServer


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/healthz":
            self.reply(200, "text/plain", "ok")
            return
        data = {
            "message": "Hello from the backend!",
            "pod": socket.gethostname(),
            "env": os.environ.get("APP_ENV", "not set"),
        }
        self.reply(200, "application/json", json.dumps(data))

    def reply(self, code, content_type, body):
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.end_headers()
        self.wfile.write(body.encode())


print("Backend listening on port 8080")
HTTPServer(("", 8080), Handler).serve_forever()
