"""What a tile DOES in the game, not just how it looks.

Right now that means hiding: a tile can conceal whoever stands in it, so tall grass can be a place
the player and the animals disappear into. Saved to the game's data/tile_props.json as
{"t": {"hides": 0.8, "name": "Tall grass"}} - one entry per tile letter in the map format.
0 means no hiding at all; 1 means you are invisible while you stand still in it."""
from __future__ import annotations

import json
from pathlib import Path

MANIFEST = "data/tile_props.json"

## The map letters the game uses, for the window and for --list.
TILES = {
    ".": "Grass", "p": "Path", "w": "Water", "t": "Tall grass", "b": "Bush", "r": "Rock",
    "a": "Acacia tree", "d": "Dead tree", "m": "Termite mound", "e": "Reeds",
}


def load(game_root: str | Path) -> dict:
    p = Path(game_root) / MANIFEST
    if not p.exists():
        return {}
    try:
        data = json.loads(p.read_text())
    except (json.JSONDecodeError, OSError):
        return {}
    return data if isinstance(data, dict) else {}


def set_hiding(game_root: str | Path, tile: str, hides: float) -> dict:
    """Sets how well one tile hides whoever stands in it (0..1) and saves. Returns the whole manifest."""
    if tile not in TILES:
        raise ValueError(f"unknown tile {tile!r}; expected one of {''.join(TILES)}")
    hides = max(0.0, min(1.0, float(hides)))
    data = load(game_root)
    entry = dict(data.get(tile, {}))
    entry["name"] = TILES[tile]
    if hides <= 0.0:
        entry.pop("hides", None)
    else:
        entry["hides"] = round(hides, 2)
    if entry.keys() <= {"name"}:
        data.pop(tile, None)
    else:
        data[tile] = entry
    p = Path(game_root) / MANIFEST
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(data, indent=1, sort_keys=True))
    return data


def hiding_of(game_root: str | Path, tile: str) -> float:
    return float(load(game_root).get(tile, {}).get("hides", 0.0))


def describe(game_root: str | Path) -> str:
    data = load(game_root)
    lines = []
    for ch, name in TILES.items():
        h = float(data.get(ch, {}).get("hides", 0.0))
        lines.append(f"{ch}  {name:<14} hides {h:.2f}" + ("  <- hiding place" if h > 0 else ""))
    return "\n".join(lines)
