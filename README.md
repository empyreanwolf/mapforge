# Tile Generator

Makes look-alike variants of a ground tile so maps stop looking repetitive.

**Windows:** double-click `run_tilegen.bat` (needs Python 3.10+; the first run installs Pillow and numpy).
1. Open tile - pick a PNG, e.g. `samples/terrain_savanna_ground_grass.png`
2. Generate - "How different" 0.2 is subtle, 0.6 is bold. Click a result to see it repeated 4x4.
3. Tick the ones you like, then "Export ticked to game". Open the game once in Godot (or run `godot --headless --import`) so it imports them.

The game reads `data/tile_variants.json`; every grass / path / water cell gets one of the tiles (the original plus variants) chosen from its map position, so a map always looks the same.

**Command line:** `python -m tilegen generate TILE.png --count 8 --strength 0.3 --game ../.. --kind grass [--replace]`
**Local API (other tools or games):** `python -m tilegen serve` then `POST http://127.0.0.1:8777/generate` with `{"png_b64": "...", "count": 6, "strength": 0.3}`.
**AI mode:** tick "AI" in the window and paste an OpenAI key (or set `OPENAI_API_KEY`); edges are cross-faded so tiles still repeat.
**Tests:** `python -m pytest tests`

How it works: `core.py` only does wrap-safe edits (roll, flip, rotate, small colour drift, soft light patches, speckles), so a tile that repeated before still repeats. Tiles that share their first/last row and column (like our grass) keep that shared edge.
