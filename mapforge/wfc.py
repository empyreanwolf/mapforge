"""Overlapping Wave Function Collapse on grids of single characters.

Learns which NxN patterns may sit next to each other from example maps (the same idea as AlexeyBond's
godot-constraint-solving "learn from example" mode), then grows a new map that only uses patterns and
neighbours seen in the examples. Deterministic for a given seed. numpy only."""
from __future__ import annotations

import math
from collections import Counter

import numpy as np

DIRS = [(0, -1), (1, 0), (0, 1), (-1, 0)]  # up, right, down, left


class Contradiction(Exception):
    pass


class PatternSet:
    def __init__(self, examples: list[list[str]], n: int = 3, symmetry: str = "mirror"):
        # symmetry: "none", "mirror" (left-right flips), or "full" (all rotations and flips; many patterns, slow)
        self.n = n
        chars = sorted({c for ex in examples for row in ex for c in row})
        self.chars = chars
        idx = {c: i for i, c in enumerate(chars)}
        counts: Counter[bytes] = Counter()
        for ex in examples:
            g = np.array([[idx[c] for c in row] for row in ex], dtype=np.uint8)
            variants = [g]
            if symmetry == "mirror":
                variants = [g, np.fliplr(g)]
            elif symmetry == "full":
                variants = []
                for k in range(4):
                    r = np.rot90(g, k)
                    variants += [r, np.fliplr(r)]
            for v in variants:
                h, w = v.shape
                for y in range(h - n + 1):
                    for x in range(w - n + 1):
                        counts[v[y:y + n, x:x + n].tobytes()] += 1
        if not counts:
            raise ValueError("examples are smaller than the pattern size")
        keys = sorted(counts)
        self.patterns = np.array([np.frombuffer(k, dtype=np.uint8).reshape(n, n) for k in keys])
        self.weights = np.array([counts[k] for k in keys], dtype=np.float64)
        self.compat = self._build_compat()
        self.compat_f = self.compat.astype(np.float32)  # for fast 'which patterns can sit next to any of these' checks

    def _build_compat(self) -> np.ndarray:
        p = self.patterns
        P = len(p)
        out = np.zeros((4, P, P), dtype=bool)

        def ids(slices: list[bytes], table: dict) -> np.ndarray:
            return np.array([table.setdefault(s, len(table)) for s in slices])

        # slices of p that must equal slices of the neighbour q
        spec = {
            0: (lambda a: a[:-1, :], lambda a: a[1:, :]),    # q above p
            1: (lambda a: a[:, 1:], lambda a: a[:, :-1]),    # q right of p
            2: (lambda a: a[1:, :], lambda a: a[:-1, :]),    # q below p
            3: (lambda a: a[:, :-1], lambda a: a[:, 1:]),    # q left of p
        }
        for d, (mine, theirs) in spec.items():
            table: dict = {}
            a = ids([mine(x).tobytes() for x in p], table)
            b = ids([theirs(x).tobytes() for x in p], table)
            out[d] = a[:, None] == b[None, :]
        return out


def solve(ps: PatternSet, width: int, height: int, seed: int, bias: dict[str, float] | None = None,
          tries: int = 12, allowed: dict[tuple[int, int], str] | None = None) -> list[str]:
    """Returns `height` strings of `width` characters. Raises Contradiction if every try fails."""
    n = ps.n
    gw, gh = width - n + 1, height - n + 1
    if gw < 1 or gh < 1:
        raise ValueError("map is smaller than the pattern size")
    weights = ps.weights.copy()
    if bias:
        centre = ps.patterns[:, n // 2, n // 2]
        for ch, f in bias.items():
            if ch in ps.chars:
                weights[centre == ps.chars.index(ch)] *= float(f)
    mask = None
    if allowed is not None:  # allowed[(x, y)] = characters that cell may hold; missing cells are free
        ok = np.ones((height, width, len(ps.chars)), dtype=bool)
        for (x, y), chars in allowed.items():
            ok[y, x, :] = [c in chars for c in ps.chars]
        mask = np.ones((gh, gw, len(weights)), dtype=bool)
        for dy in range(n):
            for dx in range(n):
                mask &= ok[dy:dy + gh, dx:dx + gw, :][:, :, ps.patterns[:, dy, dx]]
    for attempt in range(tries):
        rng = np.random.default_rng(seed * 1009 + attempt)
        try:
            wave = _run(ps, weights, gw, gh, rng, mask)
        except Contradiction:
            continue
        return _compose(ps, wave, width, height)
    raise Contradiction(f"no solution after {tries} tries; try other examples or a different seed")


def _run(ps: PatternSet, weights: np.ndarray, gw: int, gh: int, rng, mask=None) -> np.ndarray:
    P = len(weights)
    wave = np.ones((gh, gw, P), dtype=bool) if mask is None else mask.copy()
    wlw = weights * np.log(weights)
    sw = wave @ weights
    swl = wave @ wlw
    cnt = wave.sum(axis=2)
    if (cnt == 0).any():
        raise Contradiction()
    if mask is not None:
        _propagate(ps, wave, [(y, x) for y in range(gh) for x in range(gw)], weights, wlw, sw, swl, cnt)
    noise = rng.random((gh, gw)) * 1e-4
    while True:
        open_cells = cnt > 1
        if not open_cells.any():
            return wave
        ent = np.log(sw) - swl / sw + noise
        ent[~open_cells] = np.inf
        y, x = np.unravel_index(int(np.argmin(ent)), ent.shape)
        opts = np.flatnonzero(wave[y, x])
        pick = rng.choice(opts, p=weights[opts] / weights[opts].sum())
        wave[y, x, :] = False
        wave[y, x, pick] = True
        sw[y, x], swl[y, x], cnt[y, x] = weights[pick], wlw[pick], 1
        _propagate(ps, wave, [(y, x)], weights, wlw, sw, swl, cnt)


def _propagate(ps: PatternSet, wave: np.ndarray, stack: list[tuple[int, int]], weights, wlw, sw, swl, cnt) -> None:
    gh, gw, _ = wave.shape
    while stack:
        y, x = stack.pop()
        here = wave[y, x].astype(np.float32)
        for d, (dx, dy) in enumerate(DIRS):
            ny, nx = y + dy, x + dx
            if not (0 <= ny < gh and 0 <= nx < gw):
                continue
            allowed = (here @ ps.compat_f[d]) > 0
            cur = wave[ny, nx]
            new = cur & allowed
            if not new.any():
                raise Contradiction()
            k = int(new.sum())
            if k != cnt[ny, nx]:
                wave[ny, nx] = new
                sw[ny, nx] = weights[new].sum()
                swl[ny, nx] = wlw[new].sum()
                cnt[ny, nx] = k
                stack.append((ny, nx))


def _compose(ps: PatternSet, wave: np.ndarray, width: int, height: int) -> list[str]:
    n = ps.n
    gh, gw, _ = wave.shape
    grid = np.zeros((height, width), dtype=np.uint8)
    for y in range(gh):
        for x in range(gw):
            p = ps.patterns[int(np.argmax(wave[y, x]))]
            grid[y:y + n, x:x + n] = p
    return ["".join(ps.chars[v] for v in row) for row in grid]
