# Tile Generator

Tiles and maps for game levels, in one tool: look-alike tile variants, plus random savanna maps made by
wave function collapse (WFC) learned from example maps in `mapforge/examples/`. Ports the idea of AlexeyBond's
Godot WFC addon (MIT) to a standalone Python tool, so it also works for Unity or any game that reads a text grid.

## Maps

```
python -m mapforge map --width 48 --height 32 --seed 7 --out map.json --preview map.png
python -m mapforge serve      # API: POST /map, /map/validate, /map/preview, GET /map/legend
python -m mapforge mcp        # MCP server (stdio) for Claude: generate_savanna_map, validate_map, preview_map, save_map, make_tile_variants
```

Legend: `.` grass `p` path `w` water `t` tall grass `b` bush `r` rock `a` acacia `d` dead tree `m` mound `e` reeds `S` start `X` exit.
Output is `{"version":1,"rows":[...]}`, which the game loads with `MapData.from_text`. Every map has one start, 1-4 exits, all reachable (water counts as blocking here, so paths ford it). Same seed gives the same map; about 4 s for 48x32. Add your own example maps to `mapforge/examples/` to change the style.

## Tiles


**Windows:** double-click `run_mapforge.bat` (needs Python 3.10+; the first run installs Pillow and numpy).
1. Open tile - pick a PNG, e.g. `samples/terrain_savanna_ground_grass.png`
2. Generate - "How different" 0.2 is subtle, 0.6 is bold. Click a result to see it repeated 4x4.
3. Tick the ones you like, then "Export ticked to game". Open the game once in Godot (or run `godot --headless --import`) so it imports them.

The game reads `data/tile_variants.json`; every grass / path / water cell gets one of the tiles (the original plus variants) chosen from its map position, so a map always looks the same.

**Command line:** `python -m mapforge generate TILE.png --count 8 --strength 0.3 --game ../.. --kind grass [--replace]`
**Local API (other tools or games):** `python -m mapforge serve` then `POST http://127.0.0.1:8777/generate` with `{"png_b64": "...", "count": 6, "strength": 0.3}`.
**AI mode:** tick "AI" in the window and paste an OpenAI key (or set `OPENAI_API_KEY`); edges are cross-faded so tiles still repeat.
**Tests:** `python -m pytest tests`

How it works: `core.py` only does wrap-safe edits (roll, flip, rotate, small colour drift, soft light patches, speckles), so a tile that repeated before still repeats. Tiles that share their first/last row and column (like our grass) keep that shared edge.

## Soft ground transitions
`python -m mapforge transitions PATH_TILE.png --under GRASS_TILE.png --name path_on_grass --game ../digitalsafari` (MCP: `make_transition_tiles`) makes 16 tiles of the OVER ground (path) with a wobbly, feathered alpha edge, plus a preview PNG. Dual grid: a tile sits between four map cells and its index says which corners are OVER (TL 1, TR 2, BR 4, BL 8). The game draws grass everywhere, then these on top, so grass-to-path borders blend instead of showing hard squares. `--softness` (feather) and `--wobble` (how far the edge wanders) tune it; same seed, same tiles.

## What a tile does: hiding places
A tile can conceal whoever stands in it. In the window: pick a tile under **Hiding places**, drag the slider, **Save hiding to game**. Command line: `python -m mapforge props --game ../digitalsafari --tile t --hides 0.85` (`--list` shows every tile). MCP: `set_tile_hiding`. It writes `data/tile_props.json` in the game: `{"t": {"name": "Tall grass", "hides": 0.85}}`. 0 is no cover, 1 is invisible while you hold still. In the game, the player and the animals both vanish from sight while they stand in such a tile; moving fast or shooting gives you away.

## Animals per map
A map file can carry `"spawns": {"density": 1, "species": {"elephant": 0, "snake": 2}, "boss": true, "herd": 3}` (all optional): overall amount, a multiplier per species (0 = none), the Alpha Lion on/off, and the start herd size. The game's map editor has sliders for it; `save_map` (MCP) and `POST /map` accept it too.

## Claude editing maps (MCP)
`generate_savanna_map` → `edit_map` (set/rect/line/replace/clear_rect) → `walk_test` (exit distances, cut-off pockets, diagonal squeezes) → `play_map` (loads it in the real game headless and returns screenshots of the start and each exit; needs the digitalsafari checkout, env `DIGITALSAFARI`) → `save_map`.
