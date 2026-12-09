"""Soft transition tiles between two ground types (e.g. path over grass).

Uses the "dual grid" trick: a transition tile sits between four map cells, and its four corners say which of
those cells are the OVER ground. That gives 16 tiles (index = TL 1 + TR 2 + BR 4 + BL 8). Each tile is the OVER
texture with an alpha mask: the edge runs through the middle of the tile, wobbled by noise and feathered.
The game draws the base ground everywhere, then these tiles on top. Tile 0 is empty, tile 15 is solid OVER.
All 16 share one noise field that wraps, so neighbouring tiles always meet without a seam."""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
from PIL import Image

from .core import _smooth_noise, save_tile


def _smoothstep(e0: float, e1: float, x: np.ndarray) -> np.ndarray:
    t = np.clip((x - e0) / max(e1 - e0, 1e-6), 0.0, 1.0)
    return t * t * (3 - 2 * t)


def make_transition_tiles(over: Image.Image, seed: int = 1, softness: float = 0.17, wobble: float = 0.8,
                          cells: int = 3) -> list[Image.Image]:
    """16 RGBA tiles: the `over` texture with an organic, feathered alpha edge (see module doc).
    softness = feather width (0 hard .. 0.4 very soft); wobble = how far noise bends the edge;
    cells = noise detail (more = busier edge)."""
    over = over.convert("RGBA")
    w, h = over.size
    rng = np.random.default_rng(seed)
    noise = (_smooth_noise(rng, (h, w), cells) + 0.55 * _smooth_noise(rng, (h, w), cells * 3)) * wobble
    # corner values blended bilinearly: sample centres so the edge crosses the tile middle
    ys = (np.arange(h) + 0.5) / h
    xs = (np.arange(w) + 0.5) / w
    X, Y = np.meshgrid(xs, ys)
    base = np.asarray(over, dtype=np.uint8)
    tiles: list[Image.Image] = []
    for idx in range(16):
        tl, tr, br, bl = (idx >> 0) & 1, (idx >> 1) & 1, (idx >> 2) & 1, (idx >> 3) & 1
        f = (tl * (1 - X) * (1 - Y) + tr * X * (1 - Y) + br * X * Y + bl * (1 - X) * Y).astype(np.float32)
        if idx == 15:
            a = np.ones((h, w), dtype=np.float32)
        elif idx == 0:
            a = np.zeros((h, w), dtype=np.float32)
        else:
            # the noise only bends the edge where the field is mid-way, so tile borders (0 or 1) never move
            bend = noise * np.clip(1.0 - np.abs(f - 0.5) * 2.0, 0.0, 1.0)
            a = _smoothstep(0.5 - softness, 0.5 + softness, f + bend)
        out = base.copy()
        out[..., 3] = (out[..., 3].astype(np.float32) * a).astype(np.uint8)
        tiles.append(Image.fromarray(out, "RGBA"))
    return tiles


def export_transitions(tiles: list[Image.Image], name: str, over_kind: str, under_kind: str, game_root: str | Path,
                       folder: str = "assets/art/savanna/terrain_tile/transitions",
                       manifest: str = "data/tile_variants.json") -> list[str]:
    """Writes name_00.png..name_15.png into the game and lists them under "transitions" in the manifest."""
    root = Path(game_root)
    paths = []
    for i, t in enumerate(tiles):
        rel = f"{folder}/{name}_{i:02d}.png"
        save_tile(t, root / rel)
        paths.append(rel)
    mpath = root / manifest
    data = json.loads(mpath.read_text()) if mpath.exists() else {}
    data.setdefault("transitions", {})[over_kind] = {"over": over_kind, "under": under_kind, "tiles": paths}
    mpath.parent.mkdir(parents=True, exist_ok=True)
    mpath.write_text(json.dumps(data, indent=1))
    return paths


def preview_transitions(under: Image.Image, tiles: list[Image.Image], size: int = 8, seed: int = 3) -> Image.Image:
    """A random blob painted with the dual-grid rule, to eyeball the result."""
    rng = np.random.default_rng(seed)
    grid = (_smooth_noise(rng, (size, size), 3) > 0.0).astype(int)
    w, h = under.size
    out = Image.new("RGBA", ((size + 1) * w, (size + 1) * h))
    for y in range(size + 1):
        for x in range(size + 1):
            out.paste(under, (x * w, y * h))
    for j in range(size + 1):
        for i in range(size + 1):
            def cell(cx: int, cy: int) -> int:
                return int(grid[min(max(cy, 0), size - 1), min(max(cx, 0), size - 1)])
            idx = cell(i - 1, j - 1) | (cell(i, j - 1) << 1) | (cell(i, j) << 2) | (cell(i - 1, j) << 3)
            out.alpha_composite(tiles[idx], (i * w - w // 2 if i else 0, j * h - h // 2 if j else 0))
    return out
