"""Tiny local HTTP API so other tools or games can ask for tiles and maps.
  POST /generate      {"png_b64": "...", "count": 6, "strength": 0.5, "seed": 1}  ->  {"tiles": ["<b64 png>", ...]}
  POST /map           {"width": 48, "height": 32, "seed": 1, "exits": 2, "bias": {"w": 1.5}}  ->  {"rows", "text", "seed", "warnings", "png_b64"}
  POST /map/validate  {"text": "..."}  ->  {"errors": [...]}
  POST /map/preview   {"text": "..."}  ->  {"png_b64": "..."}
  GET  /map/legend    ->  {"legend": {char: [name, solid, colour]}}
  GET  /health
Local only (127.0.0.1) and stdlib only."""
from __future__ import annotations

import base64
import io
import json
from http.server import BaseHTTPRequestHandler, HTTPServer

from PIL import Image

from .core import generate_variants
from .mapgen import LEGEND, clean_spawns, generate_map, map_json, render_preview, validate_rows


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
        if self.path == "/health":
            return self._send(200, {"ok": True})
        if self.path == "/map/legend":
            return self._send(200, {"legend": {c: list(v) for c, v in LEGEND.items()}})
        self._send(404, {"error": "not found"})

    def do_POST(self) -> None:  # noqa: N802
        if self.path in ("/map", "/map/validate", "/map/preview"):
            return self._map()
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


def _png_b64(img: Image.Image) -> str:
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return base64.b64encode(buf.getvalue()).decode()


def _rows(req: dict) -> list[str]:
    text = req.get("text") or "\n".join(req.get("rows", []))
    return [r for r in text.replace("\r", "").split("\n") if r.strip() and not r.startswith("```")]


def _map(self: Handler) -> None:
    try:
        req = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
        if self.path == "/map":
            m = generate_map(int(req.get("width", 48)), int(req.get("height", 32)), int(req.get("seed", 1)),
                             int(req.get("exits", 2)), req.get("bias"))
            m["spawns"] = clean_spawns(req.get("spawns"))
            m["json"] = map_json(m["rows"], m["spawns"])
            m["png_b64"] = _png_b64(render_preview(m["rows"]))
            return self._send(200, m)
        rows = _rows(req)
        if self.path == "/map/validate":
            return self._send(200, {"errors": validate_rows(rows)})
        return self._send(200, {"png_b64": _png_b64(render_preview(rows))})
    except Exception as e:  # noqa: BLE001
        self._send(400, {"error": str(e)})


Handler._map = _map  # type: ignore[attr-defined]


def serve(port: int = 8777) -> None:
    print(f"Tile generator API on http://127.0.0.1:{port}  (Ctrl+C to stop)")
    HTTPServer(("127.0.0.1", port), Handler).serve_forever()
