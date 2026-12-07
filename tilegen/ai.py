"""Optional AI mode: asks an image model for look-alike tiles, then forces them to tile
seamlessly by cross-fading each edge. Needs OPENAI_API_KEY (or pass api_key)."""
from __future__ import annotations

import base64
import io
import json
import os
import urllib.request
import uuid

import numpy as np
from PIL import Image

PROMPT = ("A seamless top-down game ground tile, same art style, palette and lighting as the reference, "
          "same level of detail, no objects that cross the edges. Variation {n} of a set.")


def make_seamless(img: Image.Image, blend: int = 8) -> Image.Image:
    """Cross-fade opposite edges so the tile wraps. Slightly softens the outer `blend` pixels."""
    a = np.asarray(img.convert("RGBA"), dtype=np.float32)
    h, w, _ = a.shape
    b = min(blend, w // 4, h // 4)
    out = a.copy()
    for i in range(b):
        t = 0.5 * (1 - i / b)
        out[:, i] = a[:, i] * (1 - t) + a[:, w - 1 - i] * t
        out[:, w - 1 - i] = a[:, w - 1 - i] * (1 - t) + a[:, i] * t
    a = out.copy()
    for i in range(b):
        t = 0.5 * (1 - i / b)
        out[i] = a[i] * (1 - t) + a[h - 1 - i] * t
        out[h - 1 - i] = a[h - 1 - i] * (1 - t) + a[i] * t
    return Image.fromarray(np.clip(out, 0, 255).astype(np.uint8), "RGBA")


def _multipart(fields: dict, files: dict) -> tuple[bytes, str]:
    boundary = uuid.uuid4().hex
    body = io.BytesIO()
    for k, v in fields.items():
        body.write(f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode())
    for k, (name, data, ctype) in files.items():
        body.write(f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"; filename="{name}"\r\n'
                   f'Content-Type: {ctype}\r\n\r\n'.encode() + data + b"\r\n")
    body.write(f"--{boundary}--\r\n".encode())
    return body.getvalue(), f"multipart/form-data; boundary={boundary}"


def ai_variants(src: Image.Image, count: int = 4, api_key: str | None = None, model: str = "gpt-image-1") -> list[Image.Image]:
    key = api_key or os.environ.get("OPENAI_API_KEY")
    if not key:
        raise RuntimeError("AI mode needs an OpenAI API key (set OPENAI_API_KEY or paste it in the app).")
    big = src.convert("RGBA").resize((512, 512), Image.NEAREST)
    buf = io.BytesIO()
    big.save(buf, "PNG")
    out: list[Image.Image] = []
    for n in range(count):
        body, ctype = _multipart({"model": model, "prompt": PROMPT.format(n=n + 1), "size": "1024x1024"},
                                 {"image": ("tile.png", buf.getvalue(), "image/png")})
        req = urllib.request.Request("https://api.openai.com/v1/images/edits", data=body,
                                     headers={"Authorization": f"Bearer {key}", "Content-Type": ctype})
        with urllib.request.urlopen(req, timeout=180) as r:
            data = json.loads(r.read())
        raw = base64.b64decode(data["data"][0]["b64_json"])
        img = Image.open(io.BytesIO(raw)).convert("RGBA").resize(src.size, Image.LANCZOS)
        out.append(make_seamless(img))
    return out
