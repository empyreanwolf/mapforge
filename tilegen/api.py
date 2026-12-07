"""Tiny local HTTP API so other tools or games can ask for variants.
  POST /generate  {"png_b64": "...", "count": 6, "strength": 0.5, "seed": 1}  ->  {"tiles": ["<b64 png>", ...]}
  GET  /health
Local only (127.0.0.1) and stdlib only."""
from __future__ import annotations

import base64
import io
import json
from http.server import BaseHTTPRequestHandler, HTTPServer

from PIL import Image

from .core import generate_variants


class Handler(BaseHTTPRequestHandler):
    def _send(self, code: int, obj: dict) -> None:
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:  # noqa: N802
        self._send(200, {"ok": True}) if self.path == "/health" else self._send(404, {"error": "not found"})

    def do_POST(self) -> None:  # noqa: N802
        if self.path != "/generate":
            return self._send(404, {"error": "not found"})
        try:
            req = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
            src = Image.open(io.BytesIO(base64.b64decode(req["png_b64"]))).convert("RGBA")
            tiles = generate_variants(src, int(req.get("count", 6)), float(req.get("strength", 0.5)), req.get("seed"))
        except Exception as e:  # noqa: BLE001
            return self._send(400, {"error": str(e)})
        out = []
        for t in tiles:
            buf = io.BytesIO()
            t.save(buf, "PNG")
            out.append(base64.b64encode(buf.getvalue()).decode())
        self._send(200, {"tiles": out})


def serve(port: int = 8777) -> None:
    print(f"Tile generator API on http://127.0.0.1:{port}  (Ctrl+C to stop)")
    HTTPServer(("127.0.0.1", port), Handler).serve_forever()
