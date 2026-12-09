"""MCP server: lets Claude make tiles and maps. Run: python -m mapforge mcp  (stdio).
Nothing is written into a game unless a tool is called with a game_root / path."""
from __future__ import annotations

import json
from pathlib import Path

from mcp.server.fastmcp import FastMCP, Image as McpImage

from .core import generate_variants, load_tile, save_tile, seam_error
from .export import export_variants
from .mapgen import LEGEND, SPECIES, clean_spawns, edit_rows, generate_map, map_json, render_preview, validate_rows, walk_test as _walk_test

mcp = FastMCP("mapforge")


def _rows(text: str) -> list[str]:
    return [r for r in text.replace("\r", "").split("\n") if r.strip() and not r.startswith("```")]


@mcp.tool()
def map_legend() -> str:
    """The characters a map uses: name, whether it blocks walking, colour."""
    return json.dumps({c: {"name": n, "solid": s, "colour": col} for c, (n, s, col) in LEGEND.items()}, indent=1)


@mcp.tool()
def generate_savanna_map(width: int = 48, height: int = 32, seed: int = 1, exits: int = 2, water: float = 1.0,
                         trees: float = 1.0, rocks: float = 1.0, tall_grass: float = 1.0) -> str:
    """Generate a playable savanna map (wave function collapse learned from example maps).
    Returns the map as text (one char per cell, S = start, X = exit) plus any warnings. 8x8 to 96x64.
    water/trees/rocks/tall_grass are density multipliers (1.0 = like the examples, 0.5 = half, 2.0 = double)."""
    bias = {"w": water, "a": trees, "d": trees, "r": rocks, "t": tall_grass}
    m = generate_map(width, height, seed, exits, bias)
    return m["text"] + ("\n\nWARNINGS: " + "; ".join(m["warnings"]) if m["warnings"] else "")


@mcp.tool()
def validate_map(text: str) -> str:
    """Check a map is playable: one start, 1-4 exits, all exits reachable, known characters, allowed size."""
    errs = validate_rows(_rows(text))
    return "OK" if not errs else "\n".join(errs)


@mcp.tool()
def edit_map(text: str, ops: str) -> str:
    """Edit a map and get it back as text. ops is a JSON list, applied in order. Coordinates: x = column, y = row, from 0.
    {"op":"set","x":3,"y":4,"c":"a"}  one cell | {"op":"rect","x":0,"y":0,"w":5,"h":3,"c":"w"}  filled box |
    {"op":"line","x1":0,"y1":0,"x2":9,"y2":9,"c":"p"}  e.g. a path | {"op":"replace","from":"t","to":"."}  every cell |
    {"op":"clear_rect","x":2,"y":2,"w":4,"h":4}  back to grass. Tile letters: see map_legend. Run walk_test after."""
    try:
        return "\n".join(edit_rows(_rows(text), json.loads(ops)))
    except (ValueError, KeyError, json.JSONDecodeError) as e:
        return "not edited: " + str(e)


@mcp.tool()
def walk_test(text: str) -> str:
    """Walk-test a map: steps from start to each exit, free cells cut off from the start (pockets, with position),
    and diagonal squeezes (corner-touching solids with no room to pass). Fix pockets/squeezes with edit_map."""
    return json.dumps(_walk_test(_rows(text)))


@mcp.tool()
def play_map(text: str, game_root: str = "", density: float = 1.0, species: str = "") -> list:
    """Load the map in the real game (headless, software rendering, ~1 min) and return screenshots: the start and each exit.
    game_root = the digitalsafari checkout (default: env DIGITALSAFARI or ../digitalsafari). species as in save_map."""
    import os, subprocess, tempfile
    rows = _rows(text)
    errs = validate_rows(rows)
    if errs:
        return ["not played: " + "; ".join(errs)]
    root = Path(game_root or os.environ.get("DIGITALSAFARI", "") or Path(__file__).resolve().parents[2] / "digitalsafari")
    if not (root / "tools" / "playtest.sh").exists():
        return [f"game not found at {root}; pass game_root"]
    sp = {}
    if density != 1.0:
        sp["density"] = density
    if species.strip():
        sp["species"] = {k.strip(): float(v) for k, v in (q.split("=") for q in species.split(",") if "=" in q)}
    with tempfile.TemporaryDirectory() as d:
        f = Path(d) / "map.json"
        f.write_text(json.dumps(map_json(rows, sp)))
        out = Path(d) / "shots"
        r = subprocess.run([str(root / "tools" / "playtest.sh"), "map", str(out)], env={**os.environ, "DS_MAP": str(f)},
                           capture_output=True, text=True, timeout=300)
        pngs = sorted(out.glob("*.png"))
        if not pngs:
            return ["game produced no screenshots: " + (r.stdout + r.stderr)[-400:]]
        return [r.stdout.strip()] + [McpImage(data=p.read_bytes(), format="png") for p in pngs]


@mcp.tool()
def preview_map(text: str) -> McpImage:
    """A colour picture of a map so you can look at it."""
    from io import BytesIO
    buf = BytesIO()
    render_preview(_rows(text)).save(buf, "PNG")
    return McpImage(data=buf.getvalue(), format="png")


@mcp.tool()
def save_map(text: str, path: str, density: float = 1.0, species: str = "", boss: bool = True, herd: int = -1) -> str:
    """Save a map for the game (JSON) at `path`. Refuses invalid maps.
    Animal settings saved with the map: density = overall animal amount multiplier; species = comma list like
    "elephant=0,snake=2,zebra=1.5" (multiplier per species, 0 = none; species: deer elephant lion snake warthog zebra);
    boss = include the Alpha Lion; herd = zebra/deer beside the start (-1 = game default)."""
    rows = _rows(text)
    errs = validate_rows(rows)
    if errs:
        return "not saved: " + "; ".join(errs)
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    sp: dict = {}
    if density != 1.0:
        sp["density"] = density
    if species.strip():
        sp["species"] = {k.strip(): float(v) for k, v in (p.split("=") for p in species.split(",") if "=" in p)}
        bad = [k for k in sp["species"] if k not in SPECIES]
        if bad:
            return "not saved: unknown species " + ", ".join(bad)
    if not boss:
        sp["boss"] = False
    if herd >= 0:
        sp["herd"] = herd
    Path(path).write_text(json.dumps(map_json(rows, sp)))
    return f"saved {path}"


@mcp.tool()
def make_tile_variants(tile_path: str, count: int = 6, strength: float = 0.4, seed: int = 1, out_dir: str = "tile_out",
                       game_root: str = "", kind: str = "") -> str:
    """Make look-alike variants of a seamless tile (wrap-safe, still tiles). Saved to out_dir.
    With game_root and kind (e.g. grass, path, water) they are also added to that game's tile manifest."""
    src = load_tile(tile_path)
    tiles = generate_variants(src, count, strength, seed)
    stem = Path(tile_path).stem
    for i, t in enumerate(tiles, 1):
        save_tile(t, Path(out_dir) / f"{stem}_v{i:02d}.png")
    msg = f"{len(tiles)} variants in {out_dir} (source seam error {seam_error(src):.1f})"
    if game_root and kind:
        export_variants(tiles, kind, game_root)
        msg += f"; added to {game_root} as '{kind}'"
    return msg


@mcp.tool()
def make_transition_tiles(over_tile_path: str, under_tile_path: str = "", seed: int = 1, softness: float = 0.17,
                          wobble: float = 0.8, out_dir: str = "transition_out", name: str = "over",
                          game_root: str = "", over_kind: str = "path", under_kind: str = "grass") -> list:
    """Soft blends between two ground types. Makes 16 tiles (dual grid) of the OVER ground with a feathered,
    wobbly alpha edge, so grass-to-path borders blend instead of showing hard squares. softness 0 hard .. 0.4 very
    soft; wobble bends the edge. Saved to out_dir; with game_root they are added to the game's manifest
    ("transitions") and the game draws them. With under_tile_path returns a preview of a random blob."""
    from .transitions import export_transitions, make_transition_tiles as _make, preview_transitions
    over = load_tile(over_tile_path)
    tiles = _make(over, seed, softness, wobble)
    for i, t in enumerate(tiles):
        save_tile(t, Path(out_dir) / f"{name}_{i:02d}.png")
    if game_root:
        export_transitions(tiles, name, over_kind, under_kind, game_root)
    if under_tile_path:
        import io
        buf = io.BytesIO()
        preview_transitions(load_tile(under_tile_path), tiles).convert("RGB").save(buf, "PNG")
        return [f"16 transition tiles in {out_dir}", McpImage(data=buf.getvalue(), format="png")]
    return [f"16 transition tiles in {out_dir}" + (f"; added to {game_root}" if game_root else "")]


@mcp.tool()
def set_tile_hiding(game_root: str, tile: str = "", hides: float = -1.0) -> str:
    """What a tile does in the game: hiding. A tile with hiding conceals whoever stands in it, so animals
    stop seeing the player (and each other) while they hold still in it - tall grass as a hiding place.
    tile is the map letter (t tall grass, b bush, e reeds, w water...); hides 0 = no cover, 1 = invisible
    while still. Call with game_root alone to list what every tile does now."""
    from .tileprops import describe, set_hiding
    if tile and hides >= 0.0:
        set_hiding(game_root, tile, hides)
    return describe(game_root)


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()

