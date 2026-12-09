"""Savanna map generation: WFC from example maps + rules that make the result playable.

Output matches Digital Sanctuary's map text: one character per cell, S = player start, X = exit."""
from __future__ import annotations

import heapq
import json
from pathlib import Path

from PIL import Image

from .wfc import Contradiction, PatternSet, solve

EXAMPLES_DIR = Path(__file__).parent / "examples"
MIN_SIZE, MAX_SIZE = (8, 8), (160, 112)

LEGEND = {  # character -> (name, solid, colour). Mirrors MapData.TILES in the game.
    ".": ("grass", False, "#D9B84A"), "p": ("path", False, "#8B5A2B"), "w": ("water", False, "#2E8BC0"),
    "t": ("tall grass", False, "#E08A1E"), "b": ("bush", False, "#6B8E23"), "r": ("rock", True, "#808080"),
    "a": ("acacia", True, "#1B5E20"), "d": ("dead tree", True, "#4E342E"), "m": ("termite mound", True, "#B5651D"),
    "e": ("reeds", False, "#00B8A9"), "S": ("start", False, "#FF0000"), "X": ("exit", False, "#FF00FF"),
}
SOLID = {c for c, (_, s, _) in LEGEND.items() if s}
_cache: dict[tuple, PatternSet] = {}


def load_examples(paths: list[str | Path] | None = None) -> list[list[str]]:
    """Example maps as lists of rows. Start/exit markers are removed so they are not learned."""
    files = [Path(p) for p in paths] if paths else sorted(EXAMPLES_DIR.glob("*.txt"))
    out = []
    for f in files:
        text = f.read_text()
        if f.suffix == ".json":
            rows = json.loads(text)["rows"]
        else:
            rows = [r for r in text.replace("\r", "").split("\n") if r.strip() and not r.startswith("```")]
        w = max(len(r) for r in rows)
        rows = [("".join(c if c in LEGEND and c not in "SX" else "." for c in r)).ljust(w, ".") for r in rows]
        out.append(rows)
    return out


def _patterns(paths: list | None, n: int, symmetry: str = "mirror") -> PatternSet:
    key = (tuple(str(p) for p in paths) if paths else None, n, symmetry)
    if key not in _cache:
        _cache[key] = PatternSet(load_examples(paths), n=n, symmetry=symmetry)
    return _cache[key]


GROUND = {"w": "w", "p": "p"}  # everything else counts as plain ground for stage 1
PROPS_ON_GROUND = ".tbradme"


def _down(rows: list[str]) -> list[str]:
    """Halve a ground map: each 2x2 block becomes water if any water, else path if any path, else ground."""
    out = []
    for y in range(0, len(rows) - 1, 2):
        line = ""
        for x in range(0, len(rows[y]) - 1, 2):
            blk = rows[y][x:x + 2] + rows[y + 1][x:x + 2]
            line += "w" if blk.count("w") >= 2 else ("p" if "p" in blk else ".")
        out.append(line)
    return out


def _up_smooth(half: list[str], width: int, height: int) -> list[str]:
    """Double a ground map, then round the water edges with one majority pass (paths are left alone)."""
    g = [[half[min(y // 2, len(half) - 1)][min(x // 2, len(half[0]) - 1)] for x in range(width)] for y in range(height)]
    out = [row[:] for row in g]
    for y in range(height):
        for x in range(width):
            if g[y][x] == "p":
                continue
            wet = sum(1 for dy in (-1, 0, 1) for dx in (-1, 0, 1)
                      if 0 <= y + dy < height and 0 <= x + dx < width and g[y + dy][x + dx] == "w")
            out[y][x] = "w" if wet >= 5 else ("." if g[y][x] == "w" and wet <= 3 else g[y][x])
    return ["".join(r) for r in out]


def _two_stage(width: int, height: int, seed: int, bias: dict | None, examples: list | None, n: int) -> list[str]:
    """Stage 1: WFC over water / path / ground at half resolution (ponds, paths, open land), then doubled and smoothed.
    Stage 2: WFC over the full alphabet, locked to that ground (props only on land, reeds by the water)."""
    key = ("ground", tuple(str(p) for p in examples) if examples else None)
    if key not in _cache:
        ex = [_down(["".join(GROUND.get(c, ".") for c in r) for r in rows]) for rows in load_examples(examples)]
        _cache[key] = PatternSet(ex, n=3, symmetry="full")
    half = solve(_cache[key], (width + 1) // 2, (height + 1) // 2, seed, bias)
    ground = _up_smooth(half, width, height)
    props = _patterns(examples, n)
    rows = None
    for level in range(4):  # strict first, then loosen: paths free, water free, nothing locked
        allowed = {}
        for y, row in enumerate(ground):
            for x, c in enumerate(row):
                if c == "w" and level < 2:
                    allowed[(x, y)] = "w"
                elif c == "p" and level < 1:
                    allowed[(x, y)] = "p"
                elif c == "." and level < 3:
                    allowed[(x, y)] = PROPS_ON_GROUND
        try:
            rows = solve(props, width, height, seed + 7, bias, allowed=allowed, tries=6)
            break
        except Contradiction:
            continue
    if rows is None:
        rows = ground
    out = []
    for y in range(height):  # the stage 1 ground always wins
        line = ""
        for x in range(width):
            g, c = ground[y][x], rows[y][x]
            line += g if g in "wp" else (c if c not in "wp" else ".")
        out.append(line)
    return out


def _neighbors(x: int, y: int, w: int, h: int):
    for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        if 0 <= x + dx < w and 0 <= y + dy < h:
            yield x + dx, y + dy


def _cost(ch: str) -> float:
    if ch == "w":
        return 9.0
    if ch in SOLID:
        return 6.0
    return 0.6 if ch == "p" else 1.0


def _carve(g: list[list[str]], a: tuple[int, int], b: tuple[int, int]) -> None:
    """Cheapest route from a to b; water becomes a ford (path) and solid props along it are removed."""
    h, w = len(g), len(g[0])
    best = {a: 0.0}
    prev: dict = {}
    pq = [(0.0, a)]
    while pq:
        d, cur = heapq.heappop(pq)
        if cur == b:
            break
        if d > best.get(cur, 1e9):
            continue
        for n in _neighbors(*cur, w, h):
            nd = d + _cost(g[n[1]][n[0]])
            if nd < best.get(n, 1e9):
                best[n] = nd
                prev[n] = cur
                heapq.heappush(pq, (nd, n))
    cur = b
    while cur != a:
        x, y = cur
        if g[y][x] == "w" or g[y][x] in SOLID:
            g[y][x] = "p"
        cur = prev[cur]


def _reach(g: list[list[str]], start: tuple[int, int]) -> set[tuple[int, int]]:
    h, w = len(g), len(g[0])
    seen = {start}
    todo = [start]
    while todo:
        x, y = todo.pop()
        for n in _neighbors(x, y, w, h):
            ch = g[n[1]][n[0]]
            if n not in seen and ch != "w" and ch not in SOLID:
                seen.add(n)
                todo.append(n)
    return seen


def _free(ch: str) -> bool:
    return ch not in SOLID and ch != "w"


def generate_map(width: int = 48, height: int = 32, seed: int = 1, exits: int = 2,
                 bias: dict[str, float] | None = None, examples: list | None = None, pattern_size: int = 2) -> dict:
    """Returns {"rows": [...], "text": str, "seed": int, "warnings": [...]}."""
    if not (MIN_SIZE[0] <= width <= MAX_SIZE[0] and MIN_SIZE[1] <= height <= MAX_SIZE[1]):
        raise ValueError(f"size must be {MIN_SIZE} to {MAX_SIZE}")
    exits = max(1, min(4, int(exits)))
    rows = _two_stage(width, height, seed, bias, examples, pattern_size)
    g = [list(r) for r in rows]
    warnings: list[str] = []
    # start: free cell nearest the left-middle; exits: free cells near the other edges, well apart
    def nearest_free(tx: int, ty: int, taken: list[tuple[int, int]], min_gap: float) -> tuple[int, int]:
        cand = [(abs(x - tx) + abs(y - ty), x, y) for y in range(height) for x in range(width)
                if _free(g[y][x]) and all(abs(x - a) + abs(y - b) >= min_gap for a, b in taken)]
        if not cand:
            raise ValueError("no free cell for a marker")
        _, x, y = min(cand)
        return x, y
    start = nearest_free(2, height // 2, [], 0)
    targets = [(width - 3, height // 2), (width // 2, 2), (width // 2, height - 3), (width - 3, 2)]
    taken = [start]
    ex = []
    for i in range(exits):
        tx, ty = targets[i]
        p = nearest_free(tx, ty, taken, max(6, width // 5))
        taken.append(p)
        ex.append(p)
    g[start[1]][start[0]] = "S"
    for x, y in ex:
        g[y][x] = "X"
    seen = _reach(g, start)
    for e in ex:
        if e not in seen:
            _carve(g, start, e)
            seen = _reach(g, start)
    for e in ex:
        if e not in seen:
            warnings.append(f"exit at {e} still unreachable")
    out = ["".join(r) for r in g]
    return {"rows": out, "text": "\n".join(out), "seed": seed, "warnings": warnings}


def validate_rows(rows: list[str]) -> list[str]:
    """Problems that would make a map unplayable (empty list = fine)."""
    errs = []
    if not rows:
        return ["empty map"]
    w, h = max(len(r) for r in rows), len(rows)
    if w < MIN_SIZE[0] or h < MIN_SIZE[1] or w > MAX_SIZE[0] or h > MAX_SIZE[1]:
        errs.append(f"size {w}x{h} outside {MIN_SIZE}..{MAX_SIZE}")
    g = [list(r.ljust(w, ".")) for r in rows]
    bad = {c for r in rows for c in r if c not in LEGEND}
    if bad:
        errs.append(f"unknown characters: {''.join(sorted(bad))}")
    starts = [(x, y) for y in range(h) for x in range(w) if g[y][x] == "S"]
    exits = [(x, y) for y in range(h) for x in range(w) if g[y][x] == "X"]
    if len(starts) != 1:
        errs.append(f"needs exactly one start (S), has {len(starts)}")
    if not 1 <= len(exits) <= 4:
        errs.append(f"needs 1-4 exits (X), has {len(exits)}")
    if len(starts) == 1:
        seen = _reach(g, starts[0])
        for e in exits:
            if e not in seen:
                errs.append(f"exit at {e} is not reachable from the start")
    return errs


def render_preview(rows: list[str], cell: int = 14, tiles_dir: str | Path | None = None) -> Image.Image:
    """Colour-coded picture of the map (legend colours)."""
    w, h = max(len(r) for r in rows), len(rows)
    img = Image.new("RGB", (w * cell, h * cell))
    px = img.load()
    for y, r in enumerate(rows):
        for x, c in enumerate(r.ljust(w, ".")):
            col = LEGEND.get(c, LEGEND["."])[2].lstrip("#")
            rgb = tuple(int(col[i:i + 2], 16) for i in (0, 2, 4))
            for yy in range(y * cell, (y + 1) * cell):
                for xx in range(x * cell, (x + 1) * cell):
                    px[xx, yy] = rgb
    return img


SPECIES = ("deer", "elephant", "lion", "snake", "warthog", "zebra")


def clean_spawns(raw) -> dict:
    """Per-map animal settings for the game: {"density": x, "species": {name: x}, "boss": bool, "herd": n}.
    Multipliers 0..5 (0 = none of that species), herd 0..12. Unknown keys are dropped."""
    out: dict = {}
    if not isinstance(raw, dict):
        return out
    if "density" in raw:
        out["density"] = min(5.0, max(0.0, float(raw["density"])))
    if isinstance(raw.get("species"), dict):
        out["species"] = {str(k): min(5.0, max(0.0, float(v))) for k, v in raw["species"].items()}
    if "boss" in raw:
        out["boss"] = bool(raw["boss"])
    if "herd" in raw:
        out["herd"] = min(12, max(0, int(raw["herd"])))
    return out


def map_json(rows, spawns=None) -> dict:
    d = {"version": 1, "rows": list(rows)}
    s = clean_spawns(spawns)
    if s:
        d["spawns"] = s
    return d


def edit_rows(rows: list[str], ops: list[dict]) -> list[str]:
    """Apply edits: {"op":"set","x":,"y":,"c":"a"} | {"op":"rect","x":,"y":,"w":,"h":,"c":"w"} |
    {"op":"line","x1":,"y1":,"x2":,"y2":,"c":"p"} | {"op":"replace","from":"t","to":"."} |
    {"op":"clear_rect","x":,"y":,"w":,"h":} (back to grass). S and X are single/limited: moving them is done by set."""
    w = max(len(r) for r in rows)
    g = [list(r.ljust(w, ".")) for r in rows]
    h = len(g)

    def put(x, y, c):
        if c not in LEGEND:
            raise ValueError(f"unknown tile {c!r}")
        if 0 <= x < w and 0 <= y < h:
            g[y][x] = c

    for o in ops:
        k = o.get("op")
        if k == "set":
            put(int(o["x"]), int(o["y"]), o["c"])
        elif k in ("rect", "clear_rect"):
            c = o.get("c", ".") if k == "rect" else "."
            for yy in range(int(o["y"]), int(o["y"]) + int(o["h"])):
                for xx in range(int(o["x"]), int(o["x"]) + int(o["w"])):
                    put(xx, yy, c)
        elif k == "line":
            x1, y1, x2, y2 = (int(o[v]) for v in ("x1", "y1", "x2", "y2"))
            n = max(abs(x2 - x1), abs(y2 - y1), 1)
            for i in range(n + 1):
                put(round(x1 + (x2 - x1) * i / n), round(y1 + (y2 - y1) * i / n), o["c"])
        elif k == "replace":
            for row in g:
                for i, ch in enumerate(row):
                    if ch == o["from"]:
                        row[i] = o["to"]
        else:
            raise ValueError(f"unknown op {k!r}")
    return ["".join(r) for r in g]


def walk_test(rows: list[str]) -> dict:
    """Can the player get everywhere that matters? Start->each exit path length (cells), free cells cut off
    from the start (pockets), and diagonal-only squeezes (two solids touching at a corner, no room to pass)."""
    from collections import deque
    w = max(len(r) for r in rows)
    g = [list(r.ljust(w, ".")) for r in rows]
    h = len(g)
    starts = [(x, y) for y in range(h) for x in range(w) if g[y][x] == "S"]
    exits = [(x, y) for y in range(h) for x in range(w) if g[y][x] == "X"]
    out: dict = {"start": starts[0] if starts else None, "exits": [], "pockets": [], "squeezes": []}
    if not starts:
        return {**out, "ok": False, "error": "no start"}
    dist = {starts[0]: 0}
    q = deque([starts[0]])
    while q:
        x, y = q.popleft()
        for n in _neighbors(x, y, w, h):
            if n not in dist and _free(g[n[1]][n[0]]):
                dist[n] = dist[(x, y)] + 1
                q.append(n)
    for e in exits:
        out["exits"].append({"at": e, "steps": dist.get(e)})
    free = {(x, y) for y in range(h) for x in range(w) if _free(g[y][x])}
    left, seen = free - set(dist), set()
    for c in sorted(left):
        if c in seen:
            continue
        comp, todo = {c}, [c]
        while todo:
            x, y = todo.pop()
            for n in _neighbors(x, y, w, h):
                if n in left and n not in comp:
                    comp.add(n)
                    todo.append(n)
        seen |= comp
        out["pockets"].append({"cells": len(comp), "at": min(comp)})
    for y in range(h - 1):
        for x in range(w - 1):
            a, b, c, d = g[y][x], g[y][x + 1], g[y + 1][x], g[y + 1][x + 1]
            if (not _free(a) and not _free(d) and _free(b) and _free(c)) or (not _free(b) and not _free(c) and _free(a) and _free(d)):
                if (b if _free(b) else a) and not (x, y) in out["squeezes"]:
                    out["squeezes"].append((x, y))
    out["reachable_pct"] = round(100 * len(dist) / max(1, len(free)), 1)
    out["ok"] = all(e["steps"] is not None for e in out["exits"]) and bool(exits)
    return out
