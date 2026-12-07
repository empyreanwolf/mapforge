import argparse
from pathlib import Path

from .core import generate_variants, load_tile, save_tile, seam_error


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(prog="tilegen", description="Make look-alike tile variants.")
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
    elif a.cmd == "serve":
        from .api import serve
        serve(a.port)
    else:
        from .gui import run
        run()
