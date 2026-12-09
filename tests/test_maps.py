import asyncio, base64, io, json, sys, threading, urllib.request
from http.server import HTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import numpy as np
from PIL import Image

from mapforge.api import Handler
from mapforge.mapgen import LEGEND, generate_map, load_examples, render_preview, validate_rows
from mapforge.wfc import PatternSet, solve


def test_same_seed_same_map_different_seed_differs():
    a = generate_map(24, 16, seed=3)["rows"]
    assert a == generate_map(24, 16, seed=3)["rows"]
    assert a != generate_map(24, 16, seed=4)["rows"]


def test_maps_are_playable_for_many_seeds_and_sizes():
    for w, h in ((24, 16), (30, 20), (48, 32)):
        for seed in (1, 2, 3):
            m = generate_map(w, h, seed=seed, exits=1 + seed % 3)
            rows = m["rows"]
            assert len(rows) == h and all(len(r) == w for r in rows)
            assert set("".join(rows)) <= set(LEGEND)
            assert validate_rows(rows) == [], (w, h, seed)
            assert not m["warnings"]


def test_density_knobs_move_the_water_amount():
    def water(f):
        return sum(generate_map(30, 20, seed=s, bias={"w": f})["text"].count("w") for s in (1, 2, 3, 4))
    assert water(4.0) > water(0.25)


def test_validate_catches_unplayable_maps():
    ok = generate_map(24, 16, seed=1)["rows"]
    assert validate_rows([r.replace("S", ".") for r in ok])  # no start
    assert validate_rows([r.replace("X", ".") for r in ok])  # no exit
    assert validate_rows([r.replace(".", "?") for r in ok])  # unknown characters
    walled = [list(r) for r in ok]
    sx, sy = next((x, y) for y, r in enumerate(ok) for x, c in enumerate(r) if c == "S")
    for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        if 0 <= sy + dy < len(ok) and 0 <= sx + dx < len(ok[0]):
            walled[sy + dy][sx + dx] = "r"
    assert any("not reachable" in e for e in validate_rows(["".join(r) for r in walled]))
    assert validate_rows(["....", "...."])  # too small


def test_wfc_only_uses_neighbours_seen_in_the_examples():
    ex = [["ab" * 6] * 6, ["ba" * 6] * 6]  # stripes
    ps = PatternSet(ex, n=2, symmetry="none")
    out = solve(ps, 10, 8, seed=1)
    for r in out:
        assert all(r[i] != r[i + 1] for i in range(len(r) - 1))  # stripes never repeat a letter side by side


def test_wfc_locked_cells_are_respected():
    ps = PatternSet(load_examples(), n=2)
    locked = {(x, 3): "w" for x in range(2, 6)}
    out = solve(ps, 16, 8, seed=2, allowed=locked)
    assert all(out[3][x] == "w" for x in range(2, 6))


def test_preview_is_an_image_of_the_right_size():
    img = render_preview(["..w", "pSX"], cell=5)
    assert img.size == (15, 10)


def _serve():
    srv = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, f"http://127.0.0.1:{srv.server_port}"


def _post(url, body):
    r = urllib.request.Request(url, data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    return json.loads(urllib.request.urlopen(r).read())


def test_api_map_validate_preview_and_legend():
    srv, base = _serve()
    try:
        m = _post(base + "/map", {"width": 24, "height": 16, "seed": 2})
        assert validate_rows(m["rows"]) == []
        assert Image.open(io.BytesIO(base64.b64decode(m["png_b64"]))).size == (24 * 14, 16 * 14)
        assert _post(base + "/map/validate", {"text": m["text"]})["errors"] == []
        assert _post(base + "/map/validate", {"text": "...."})["errors"]
        assert "png_b64" in _post(base + "/map/preview", {"text": m["text"]})
        legend = json.loads(urllib.request.urlopen(base + "/map/legend").read())["legend"]
        assert legend["w"][0] == "water"
    finally:
        srv.shutdown()


def test_mcp_tools(tmp_path):
    from mapforge import mcp_server as ms

    async def run():
        names = {t.name for t in await ms.mcp.list_tools()}
        assert {"generate_savanna_map", "validate_map", "preview_map", "save_map", "make_tile_variants", "map_legend"} <= names
        res = await ms.mcp.call_tool("generate_savanna_map", {"width": 24, "height": 16, "seed": 5})
        text = res[0][0].text if isinstance(res, tuple) else res[0].text
        mp = text.split("\n\nWARNINGS")[0]
        ok = await ms.mcp.call_tool("validate_map", {"text": mp})
        assert "OK" in (ok[0][0].text if isinstance(ok, tuple) else ok[0].text)
        saved = await ms.mcp.call_tool("save_map", {"text": mp, "path": str(tmp_path / "m.json")})
        assert (tmp_path / "m.json").exists()
        data = json.loads((tmp_path / "m.json").read_text())
        assert data["version"] == 1 and len(data["rows"]) == 16
        bad = await ms.mcp.call_tool("save_map", {"text": "....", "path": str(tmp_path / "bad.json")})
        assert not (tmp_path / "bad.json").exists()
    asyncio.run(run())


def test_spawn_settings_are_cleaned_and_saved(tmp_path):
    from mapforge.mapgen import clean_spawns, map_json
    assert clean_spawns({"density": 99, "species": {"zebra": -1}, "herd": 500, "junk": 1}) == {"density": 5.0, "species": {"zebra": 0.0}, "herd": 12}
    assert "spawns" not in map_json(["...."])
    srv, base = _serve()
    try:
        m = _post(base + "/map", {"width": 24, "height": 16, "seed": 2, "spawns": {"species": {"elephant": 0}, "boss": False}})
        assert m["json"]["spawns"] == {"species": {"elephant": 0.0}, "boss": False}
    finally:
        srv.shutdown()


def test_mcp_save_map_with_animals(tmp_path):
    from mapforge import mcp_server as ms
    mp = generate_map(24, 16, seed=5)["text"]
    async def run():
        await ms.mcp.call_tool("save_map", {"text": mp, "path": str(tmp_path / "a.json"), "species": "elephant=0,snake=2", "boss": False, "density": 1.5})
        bad = await ms.mcp.call_tool("save_map", {"text": mp, "path": str(tmp_path / "b.json"), "species": "dragon=2"})
        return bad
    asyncio.run(run())
    d = json.loads((tmp_path / "a.json").read_text())
    assert d["spawns"] == {"density": 1.5, "species": {"elephant": 0.0, "snake": 2.0}, "boss": False}
    assert not (tmp_path / "b.json").exists()


def test_edit_and_walk_test():
    from mapforge.mapgen import edit_rows, walk_test
    rows = edit_rows(["S....X", "......", "......", "......", "......", "......", "......", "......"], [{"op": "rect", "x": 3, "y": 0, "w": 1, "h": 8, "c": "r"}])
    assert rows[0][3] == "r" and rows[7][3] == "r"
    r = walk_test(rows)
    assert not r["ok"] and r["exits"][0]["steps"] is None and r["pockets"]
    rows = edit_rows(rows, [{"op": "set", "x": 3, "y": 4, "c": "."}])
    assert walk_test(rows)["ok"]
    r = walk_test(edit_rows(rows, [{"op": "set", "x": 2, "y": 3, "c": "r"}, {"op": "set", "x": 3, "y": 5, "c": "."}]))
    assert r["exits"][0]["steps"] is not None


def test_transition_tiles_meet_at_shared_edges():
    from PIL import Image
    import numpy as np
    from mapforge.transitions import make_transition_tiles
    tiles = make_transition_tiles(Image.new("RGBA", (32, 32), (200, 120, 40, 255)), seed=2)
    assert len(tiles) == 16
    a = [np.asarray(t)[..., 3].astype(float) for t in tiles]
    assert a[0].max() == 0 and a[15].min() == 255
    # tile 2 (TR set) sits left of tile 1 (TL set): the edge they share has the same corners (1,0)
    assert abs(a[2][:, -1] - a[1][:, 0]).mean() < 40


def test_tile_hiding_is_saved_and_cleared(tmp_path):
    from mapforge.tileprops import hiding_of, set_hiding
    set_hiding(tmp_path, "t", 0.8)
    assert hiding_of(tmp_path, "t") == 0.8
    assert hiding_of(tmp_path, ".") == 0.0
    set_hiding(tmp_path, "t", 0.0)
    assert hiding_of(tmp_path, "t") == 0.0


def test_unknown_tile_is_refused(tmp_path):
    import pytest
    from mapforge.tileprops import set_hiding
    with pytest.raises(ValueError):
        set_hiding(tmp_path, "Z", 0.5)
