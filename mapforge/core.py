"""Rule-based variant generation. Every operation is wrap-safe, so a tile that tiled before
still tiles after: colour shifts, rolls, flips, low-frequency light noise and speckles that
wrap around the edges."""
from __future__ import annotations

import colorsys
import random
from pathlib import Path

import numpy as np
from PIL import Image


def load_tile(path: str | Path) -> Image.Image:
    return Image.open(path).convert("RGBA")


def save_tile(img: Image.Image, path: str | Path) -> None:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    img.save(path)


def seam_error(img: Image.Image) -> float:
    """How different the left/right and top/bottom edges are (0 = perfectly seamless)."""
    a = np.asarray(img.convert("RGB"), dtype=np.float32)
    h = np.abs(a[:, 0] - a[:, -1]).mean()
    v = np.abs(a[0] - a[-1]).mean()
    return float((h + v) / 2.0)


def tile_check(img: Image.Image, n: int = 3) -> Image.Image:
    """The tile repeated n x n, to eyeball seams."""
    w, h = img.size
    out = Image.new("RGBA", (w * n, h * n))
    for y in range(n):
        for x in range(n):
            out.paste(img, (x * w, y * h))
    return out


def _smooth_noise(rng: np.random.Generator, size: tuple[int, int], cells: int) -> np.ndarray:
    """Wrap-safe low-frequency noise in -1..1: random grid, cosine-interpolated with wrap."""
    h, w = size
    grid = rng.uniform(-1.0, 1.0, (cells, cells)).astype(np.float32)
    ys = np.linspace(0, cells, h, endpoint=False)
    xs = np.linspace(0, cells, w, endpoint=False)
    y0 = np.floor(ys).astype(int)
    x0 = np.floor(xs).astype(int)
    ty = (1 - np.cos((ys - y0) * np.pi)) / 2
    tx = (1 - np.cos((xs - x0) * np.pi)) / 2
    y1 = (y0 + 1) % cells
    x1 = (x0 + 1) % cells
    g00 = grid[np.ix_(y0 % cells, x0 % cells)]
    g01 = grid[np.ix_(y0 % cells, x1)]
    g10 = grid[np.ix_(y1, x0 % cells)]
    g11 = grid[np.ix_(y1, x1)]
    top = g00 * (1 - tx)[None, :] + g01 * tx[None, :]
    bot = g10 * (1 - tx)[None, :] + g11 * tx[None, :]
    return top * (1 - ty)[:, None] + bot * ty[:, None]


def _hsv_shift(rgb: np.ndarray, dh: float, ds: float, dv: float) -> np.ndarray:
    """Shift hue (turns), scale saturation and value. rgb is float 0..255, shape (h, w, 3)."""
    x = rgb / 255.0
    mx = x.max(axis=2)
    mn = x.min(axis=2)
    d = mx - mn
    v = mx
    s = np.where(mx > 1e-6, d / np.maximum(mx, 1e-6), 0.0)
    r, g, b = x[..., 0], x[..., 1], x[..., 2]
    h = np.zeros_like(mx)
    dd = np.maximum(d, 1e-6)
    h = np.where(mx == r, ((g - b) / dd) % 6.0, h)
    h = np.where(mx == g, (b - r) / dd + 2.0, h)
    h = np.where(mx == b, (r - g) / dd + 4.0, h)
    h = np.where(d < 1e-6, 0.0, h) / 6.0
    h = (h + dh) % 1.0
    s = np.clip(s * (1.0 + ds), 0.0, 1.0)
    v = np.clip(v * (1.0 + dv), 0.0, 1.0)
    i = np.floor(h * 6.0).astype(int) % 6
    f = h * 6.0 - np.floor(h * 6.0)
    p = v * (1 - s)
    q = v * (1 - f * s)
    t = v * (1 - (1 - f) * s)
    out = np.zeros_like(x)
    for k, (rr, gg, bb) in enumerate([(v, t, p), (q, v, p), (p, v, t), (p, q, v), (t, p, v), (v, p, q)]):
        m = i == k
        out[..., 0] = np.where(m, rr, out[..., 0])
        out[..., 1] = np.where(m, gg, out[..., 1])
        out[..., 2] = np.where(m, bb, out[..., 2])
    return out * 255.0


def _speckles(rgb: np.ndarray, rng: np.random.Generator, count: int, strength: float) -> np.ndarray:
    """Tiny dark and light dots (grass blades, grit) placed with wrap-around."""
    h, w, _ = rgb.shape
    out = rgb.copy()
    for _ in range(count):
        x = int(rng.integers(0, w))
        y = int(rng.integers(0, h))
        light = rng.random() < 0.45
        amt = (1 if light else -1) * rng.uniform(14, 34) * strength
        length = int(rng.integers(1, 4))
        for k in range(length):
            out[(y - k) % h, x % w] += amt
    return out


def one_variant(src: Image.Image, rng: np.random.Generator, strength: float = 0.5, flavour: str = "auto") -> Image.Image:
    """One new tile from `src`. strength 0..1: how far it may drift from the original."""
    strength = float(np.clip(strength, 0.0, 1.0))
    rgba = np.asarray(src.convert("RGBA"), dtype=np.float32)
    # Some tiles repeat their first row/column as the last (a "shared edge"). Work on the true
    # period and put the shared edge back afterwards, or a roll would bury a double line inside.
    dup_x = float(np.abs(rgba[:, 0] - rgba[:, -1]).mean()) < 0.5
    dup_y = float(np.abs(rgba[0] - rgba[-1]).mean()) < 0.5
    if dup_x:
        rgba = rgba[:, :-1]
    if dup_y:
        rgba = rgba[:-1]
    rgb = rgba[..., :3].copy()
    alpha = rgba[..., 3]
    h, w, _ = rgb.shape
    # 1. geometry: roll so features land elsewhere, sometimes mirror / rotate
    rgb = np.roll(rgb, (int(rng.integers(0, rgb.shape[0])), int(rng.integers(0, rgb.shape[1]))), axis=(0, 1))
    if rng.random() < 0.5:
        rgb = rgb[:, ::-1]
    if rng.random() < 0.5:
        rgb = rgb[::-1]
    if rgb.shape[0] == rgb.shape[1] and rng.random() < 0.5:
        rgb = np.rot90(rgb, int(rng.integers(1, 4)))
    # 2. colour drift
    rgb = _hsv_shift(rgb, rng.uniform(-0.012, 0.012) * strength * 2,
                     rng.uniform(-0.18, 0.18) * strength * 2, rng.uniform(-0.10, 0.10) * strength * 2)
    # 3. broad light/dark patches (wrap-safe)
    patch = _smooth_noise(rng, (h, w), int(rng.integers(2, 5)))
    rgb = rgb * (1.0 + patch[..., None] * 0.14 * strength * 2)
    # 4. fine detail
    rgb = _speckles(rgb, rng, int(14 + 50 * strength), strength * 1.4)
    out = np.clip(np.dstack([rgb, alpha]), 0, 255).astype(np.uint8)
    if dup_x:
        out = np.concatenate([out, out[:, :1]], axis=1)
    if dup_y:
        out = np.concatenate([out, out[:1]], axis=0)
    return Image.fromarray(out, "RGBA")


def _distance(a: Image.Image, b: Image.Image) -> float:
    return float(np.abs(np.asarray(a, dtype=np.float32) - np.asarray(b, dtype=np.float32)).mean())


def generate_variants(src: Image.Image, count: int = 8, strength: float = 0.5, seed: int | None = None,
                      min_difference: float = 6.0) -> list[Image.Image]:
    """`count` distinct variants. Ones too close to the source or to each other are re-rolled."""
    seed = random.randrange(1 << 30) if seed is None else seed
    rng = np.random.default_rng(seed)
    out: list[Image.Image] = []
    tries = 0
    while len(out) < count and tries < count * 40:
        tries += 1
        cand = one_variant(src, rng, strength)
        floor = min_difference * (0.5 + strength)
        if _distance(cand, src) < floor * 0.5:
            continue
        if any(_distance(cand, o) < floor for o in out):
            continue
        out.append(cand)
    return out
