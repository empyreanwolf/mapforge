"""Writing variants where the game expects them, plus a manifest the game reads."""
from __future__ import annotations

import json
from pathlib import Path

from PIL import Image

from .core import save_tile


def export_variants(images: list[Image.Image], kind: str, game_root: str | Path,
                    folder: str = "assets/art/savanna/terrain_tile/variants",
                    manifest: str = "data/tile_variants.json", replace: bool = False) -> list[str]:
    """Saves kind_v01.png... under the game's art folder and lists them in the manifest.
    The game picks one at random (by map position) for every cell of that kind."""
    root = Path(game_root)
    mpath = root / manifest
    data = json.loads(mpath.read_text()) if mpath.exists() else {}
    paths: list[str] = [] if replace else list(data.get(kind, []))
    start = len(paths) + 1
    for i, img in enumerate(images):
        rel = f"{folder}/{kind}_v{start + i:02d}.png"
        save_tile(img, root / rel)
        paths.append(rel)
    data[kind] = paths
    mpath.parent.mkdir(parents=True, exist_ok=True)
    mpath.write_text(json.dumps(data, indent=1))
    return paths
