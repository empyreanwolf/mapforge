"""Draws the bundled example savanna maps (what the generator learns from). Run once; the output is checked in."""
import math
import random
import sys
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "mapforge" / "examples"


def make(seed: int, w: int = 36, h: int = 24) -> list[str]:
    r = random.Random(seed)
    g = [["."] * w for _ in range(h)]
    # ponds
    for _ in range(r.randint(1, 2)):
        cx, cy, rx, ry = r.randint(6, w - 7), r.randint(5, h - 6), r.randint(3, 5), r.randint(2, 4)
        for y in range(h):
            for x in range(w):
                if ((x - cx) / rx) ** 2 + ((y - cy) / ry) ** 2 + r.random() * 0.25 < 1:
                    g[y][x] = "w"
        for y in range(h):
            for x in range(w):  # reeds and tall grass on the shore
                if g[y][x] == "." and any(0 <= y + dy < h and 0 <= x + dx < w and g[y + dy][x + dx] == "w" for dx in (-1, 0, 1) for dy in (-1, 0, 1)):
                    g[y][x] = "e" if r.random() < 0.35 else ("t" if r.random() < 0.3 else ".")
    # a winding path
    y = r.randint(4, h - 5)
    for x in range(w):
        for dy in (0, 1):
            if 0 <= y + dy < h and g[y + dy][x] in ".te":
                g[y + dy][x] = "p"
        y = max(1, min(h - 3, y + r.choice([-1, 0, 0, 1])))
    # tall grass patches, groves of acacia with bushes, scattered props
    for _ in range(r.randint(2, 4)):
        cx, cy = r.randint(2, w - 3), r.randint(2, h - 3)
        for _ in range(r.randint(8, 18)):
            x, y = cx + r.randint(-3, 3), cy + r.randint(-2, 2)
            if 0 <= x < w and 0 <= y < h and g[y][x] == ".":
                g[y][x] = "t"
    for _ in range(r.randint(2, 3)):
        cx, cy = r.randint(3, w - 4), r.randint(3, h - 4)
        for _ in range(r.randint(3, 6)):
            x, y = cx + r.randint(-3, 3), cy + r.randint(-2, 2)
            if 0 <= x < w and 0 <= y < h and g[y][x] in ".t":
                g[y][x] = "a"
        for _ in range(r.randint(2, 5)):
            x, y = cx + r.randint(-4, 4), cy + r.randint(-3, 3)
            if 0 <= x < w and 0 <= y < h and g[y][x] == ".":
                g[y][x] = "b"
    for ch, k in (("r", r.randint(2, 4)), ("d", r.randint(1, 3)), ("m", r.randint(1, 2)), ("b", r.randint(3, 6))):
        for _ in range(k):
            x, y = r.randint(0, w - 1), r.randint(0, h - 1)
            if g[y][x] == ".":
                g[y][x] = ch
    return ["".join(row) for row in g]


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    for i, seed in enumerate((11, 23, 42, 57, 91), 1):
        (OUT / f"savanna_{i}.txt").write_text("\n".join(make(seed)) + "\n")
    print("wrote", len(list(OUT.glob("*.txt"))), "examples")
