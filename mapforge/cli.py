import argparse
from pathlib import Path

from .core import generate_variants, load_tile, save_tile, seam_error


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(prog="mapforge", description="Tiles and maps for game levels.")
    sub = ap.add_subparsers(dest="cmd")
    g = sub.add_parser("generate", help="make variants of one tile")
    g.add_argument("tile")
    g.add_argument("--count", type=int, default=8)
    g.add_argument("--strength", type=float, default=0.5)
    g.add_argument("--seed", type=int)
    g.add_argument("--out", default="out")
    g.add_argument("--game", help="game root: also export into the game and update its manifest")
    g.add_argument("--replace", action="store_true", help="replace the kind in the manifest instead of adding")
    g.add_argument("--kind", help="tile kind for the manifest, e.g. grass")
    tr = sub.add_parser("transitions", help="16 soft transition tiles (OVER ground bleeding into UNDER ground)")
    tr.add_argument("over", help="the ground that spreads, e.g. the path tile")
    tr.add_argument("--under", help="the ground beneath, only used for the preview PNG")
    tr.add_argument("--name", default="over")
    tr.add_argument("--seed", type=int, default=1)
    tr.add_argument("--softness", type=float, default=0.17)
    tr.add_argument("--wobble", type=float, default=0.8)
    tr.add_argument("--out", default="out")
    tr.add_argument("--game", help="game root: also export into the game and update its manifest")
    tr.add_argument("--over-kind", default="path")
    tr.add_argument("--under-kind", default="grass")
    pr = sub.add_parser("props", help="what a tile does in the game: hiding places")
    pr.add_argument("--game", required=True, help="game root")
    pr.add_argument("--tile", help="map letter, e.g. t for tall grass")
    pr.add_argument("--hides", type=float, help="0 = no cover, 1 = invisible while still")
    pr.add_argument("--list", action="store_true", help="show every tile and its hiding")
    m = sub.add_parser("map", help="generate a savanna map")
    m.add_argument("--width", type=int, default=48)
    m.add_argument("--height", type=int, default=32)
    m.add_argument("--seed", type=int, default=1)
    m.add_argument("--exits", type=int, default=2)
    m.add_argument("--out", help="write JSON for the game here (otherwise prints the text)")
    m.add_argument("--preview", help="also write a PNG preview here")
    sub.add_parser("mcp", help="run the MCP server (stdio) for Claude")
    s = sub.add_parser("serve", help="run the local API")
    s.add_argument("--port", type=int, default=8777)
    sub.add_parser("gui", help="open the window")
    a = ap.parse_args(argv)
    if a.cmd == "generate":
        src = load_tile(a.tile)
        tiles = generate_variants(src, a.count, a.strength, a.seed)
        stem = Path(a.tile).stem
        for i, t in enumerate(tiles, 1):
            save_tile(t, Path(a.out) / f"{stem}_v{i:02d}.png")
        print(f"{len(tiles)} variants in {a.out}  (seam error of source {seam_error(src):.1f})")
        if a.game and a.kind:
            from .export import export_variants
            export_variants(tiles, a.kind, a.game, replace=a.replace)
            print(f"exported into {a.game} as '{a.kind}'")
    elif a.cmd == "props":
        from .tileprops import describe, set_hiding
        if a.tile is not None and a.hides is not None:
            set_hiding(a.game, a.tile, a.hides)
            print(f"{a.tile} hides {a.hides}")
        print(describe(a.game))
    elif a.cmd == "transitions":
        from .transitions import export_transitions, make_transition_tiles, preview_transitions
        over = load_tile(a.over)
        tiles = make_transition_tiles(over, a.seed, a.softness, a.wobble)
        for i, t in enumerate(tiles):
            save_tile(t, Path(a.out) / f"{a.name}_{i:02d}.png")
        if a.under:
            preview_transitions(load_tile(a.under), tiles).save(Path(a.out) / f"{a.name}_preview.png")
        print(f"16 transition tiles in {a.out}")
        if a.game:
            export_transitions(tiles, a.name, a.over_kind, a.under_kind, a.game)
            print(f"exported into {a.game} as transitions/{a.over_kind}")
    elif a.cmd == "map":
        import json
        from .mapgen import generate_map, render_preview
        m = generate_map(a.width, a.height, a.seed, a.exits)
        if a.out:
            Path(a.out).parent.mkdir(parents=True, exist_ok=True)
            Path(a.out).write_text(json.dumps({"version": 1, "rows": m["rows"]}))
            print(f"map {a.width}x{a.height} seed {a.seed} written to {a.out}")
        else:
            print(m["text"])
        if a.preview:
            render_preview(m["rows"]).save(a.preview)
        for w in m["warnings"]:
            print("warning:", w)
    elif a.cmd == "mcp":
        from .mcp_server import main as run_mcp
        run_mcp()
    elif a.cmd == "serve":
        from .api import serve
        serve(a.port)
    else:
        from .gui import run
        run()
