# Tile Generator - handoff

Spun out of the Digital Sanctuary game (empyreanwolf/digitalsafari), where it was built. It now develops on its own; the game only consumes its output.

## What it is
A standalone tool that takes one ground tile (PNG, 64x64 in our game) and produces look-alike variants so maps do not look repetitive. Windows-first (double-click `run_mapforge.bat`), but the core is plain Python.

## Layout
- `mapforge/core.py` - rule engine. `generate_variants(src, count, strength, seed)` returns distinct variants. Only wrap-safe edits: roll, flip, rot90, small HSV drift, soft wrapped light patches, wrapped speckles. Handles tiles that share their first/last row+column (our grass does): it works on the true period and puts the shared edge back. Also `seam_error`, `tile_check`.
- `mapforge/ai.py` - optional OpenAI image-edit mode (`gpt-image-1`, needs a key) + `make_seamless` edge cross-fade. UNTESTED against the real API.
- `mapforge/export.py` - writes `<kind>_vNN.png` into the game's art folder and appends to the game manifest `data/tile_variants.json` (`{"grass": ["assets/.../grass_v01.png", ...]}`).
- `mapforge/api.py` - stdlib local HTTP API: `POST /generate {png_b64,count,strength,seed}` -> `{tiles:[b64 png]}`, `GET /health`. 127.0.0.1 only, CORS open. Nothing depends on it yet.
- `mapforge/cli.py` - `generate`, `serve`, `gui`.
- `mapforge/gui.py` - tkinter window (open tile, count, "how different" slider, seed, rules/AI mode, preview grid with tick boxes, click a tile for a 4x4 repeat preview, export to game or folder). UNTESTED visually: it was written in a Linux sandbox without tkinter.
- `samples/` - the three base tiles from the game (grass, path, water) for trying it out.
- `tests/` - 8 pytest tests (`python -m pytest tests`): distinctness, determinism, colour family, strength, no new seams, AI seam fix, export + manifest, API round trip.

## How the game uses it
`MapPainter.ground_choices()` in the game loads `data/tile_variants.json`, offers base + variants per kind (grass/path/water), and picks one per cell by `hash(cell)`. Tested lesson: textures loaded for the first time inside a `_draw` render blank once, so the game preloads and redraws a few frames later. Strength 0.2 looked natural; 0.45 made a visible checkerboard.

## Known gaps / ideas
1. Open the GUI on Windows and fix whatever breaks (first real run). Consider PyInstaller to ship an .exe.
2. AI mode needs a real test; prompt in `ai.py`. Costs money per image; maybe add a cost warning and a size check.
3. Variants are only recolor/shuffle of the source. Richer: patch-based synthesis (texture quilting), or feature-aware speckles per kind (pebbles for path, ripples for water).
4. Props (bush, rock, tree) are not supported; they are not tileable, needs a different approach.
5. Multi-tile output (edge/transition tiles such as grass-to-path) is not done.
6. Keep `strength` conservative by default for ground (0.2-0.3).
7. Add a quality score (reject variants too close to the source) beyond the current simple distance floor.

## Map generator (added 0.2.0)
- `mapforge/wfc.py`: overlapping WFC (PatternSet, solve with locked cells, restarts on contradiction).
- `mapforge/mapgen.py`: two stages. Stage 1 = ground (water/path) at half resolution, N=3 full symmetry. Stage 2 = props on grass, N=2, ground locked, loosened in 4 levels if it contradicts. Then S near the left, X at the edges, A* carves anything unreachable. N=3 on the full alphabet is far too slow (P~1400+), do not go back.
- `mcp_server.py` needs `mcp<2`. Tests: `python -m pytest tests` (17, ~30 s).
- Not tested: GUI map tab (none yet), Unity.
