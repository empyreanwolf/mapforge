import base64, io, json, sys, threading, urllib.request
from http.server import HTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import numpy as np
from PIL import Image

from mapforge import generate_variants, seam_error
from mapforge.api import Handler
from mapforge.ai import make_seamless
from mapforge.export import export_variants

SRC = Image.open(Path(__file__).resolve().parents[1] / "samples/terrain_savanna_ground_grass.png").convert("RGBA")


def test_variants_are_distinct_same_size_opaque():
    v = generate_variants(SRC, 8, 0.5, seed=1)
    assert len(v) == 8
    assert all(t.size == SRC.size for t in v)
    arrs = [np.asarray(t, dtype=np.int16) for t in v]
    for i in range(len(arrs)):
        for j in range(i + 1, len(arrs)):
            assert np.abs(arrs[i] - arrs[j]).mean() > 3
    assert all(np.asarray(t)[..., 3].min() == 255 for t in v)


def test_same_seed_same_result():
    a = generate_variants(SRC, 3, 0.5, seed=7)
    b = generate_variants(SRC, 3, 0.5, seed=7)
    assert all(list(x.getdata()) == list(y.getdata()) for x, y in zip(a, b))


def test_similar_to_source_colour():
    mean_src = np.asarray(SRC.convert("RGB"), dtype=np.float32).mean(axis=(0, 1))
    for t in generate_variants(SRC, 6, 0.5, seed=3):
        m = np.asarray(t.convert("RGB"), dtype=np.float32).mean(axis=(0, 1))
        assert np.abs(m - mean_src).max() < 40, "stays in the same colour family"


def test_strength_controls_drift():
    def drift(s):
        return np.mean([np.abs(np.asarray(t, dtype=np.float32) - np.asarray(SRC, dtype=np.float32)).mean()
                        for t in generate_variants(SRC, 6, s, seed=5)])
    assert drift(0.1) < drift(0.9)


def test_wrap_safe_does_not_add_seam():
    base = seam_error(SRC)
    worst = max(seam_error(t) for t in generate_variants(SRC, 8, 0.6, seed=2))
    assert worst < base + 6.0


def test_make_seamless_reduces_seam():
    rng = np.random.default_rng(0)
    noisy = Image.fromarray(rng.integers(0, 255, (64, 64, 4), dtype=np.uint8), "RGBA")
    assert seam_error(make_seamless(noisy)) < seam_error(noisy)


def test_export_writes_files_and_manifest(tmp_path):
    v = generate_variants(SRC, 3, 0.5, seed=1)
    p = export_variants(v, "grass", tmp_path)
    assert len(p) == 3 and (tmp_path / p[0]).exists()
    p2 = export_variants(v[:1], "grass", tmp_path)
    assert len(p2) == 4, "second export appends"
    assert json.loads((tmp_path / "data/tile_variants.json").read_text())["grass"] == p2


def test_api_generate():
    srv = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    buf = io.BytesIO(); SRC.save(buf, "PNG")
    body = json.dumps({"png_b64": base64.b64encode(buf.getvalue()).decode(), "count": 3, "seed": 1}).encode()
    r = urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{srv.server_port}/generate", data=body))
    tiles = json.loads(r.read())["tiles"]
    srv.shutdown()
    assert len(tiles) == 3
    assert Image.open(io.BytesIO(base64.b64decode(tiles[0]))).size == SRC.size
