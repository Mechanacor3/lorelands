import base64
import email
import email.policy
import gzip
import io
import json
import threading
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer

import numpy as np
import pytest
from PIL import Image

from lorelands import atlas as atlas_module
from lorelands import maps
from lorelands import paint as painter
from lorelands.atlas import Atlas
from lorelands.export import export
from lorelands.serve import make_server


def start(server):
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


@pytest.fixture
def image_server(monkeypatch):
    """Stand in for vLLM-Omni: JSON to /generations, multipart to /edits, base64 PNG back."""
    calls = []

    class Handler(BaseHTTPRequestHandler):
        size = 1024

        def do_POST(self):
            body = self.rfile.read(int(self.headers["Content-Length"]))
            if self.headers["Content-Type"] == "application/json":
                fields, images = json.loads(body), []
            else:
                head = f"Content-Type: {self.headers['Content-Type']}\r\n\r\n".encode()
                parts = list(email.message_from_bytes(head + body, policy=email.policy.HTTP).iter_parts())
                named = [(p.get_param("name", header="content-disposition"), p) for p in parts]
                images = [Image.open(io.BytesIO(p.get_payload(decode=True))).size for n, p in named if n == "image"]
                fields = {n: p.get_payload(decode=True).decode().strip() for n, p in named if n != "image"}
            calls.append((self.path, fields, images, self.headers.get("Authorization")))
            if fields["prompt"] == "fail":
                answer, status = b'{"detail": "Invalid size format"}', 400
            else:
                picture = io.BytesIO()
                Image.new("RGB", (self.size, self.size), "teal").save(picture, "PNG")
                answer, status = json.dumps({"data": [{"b64_json": base64.b64encode(picture.getvalue()).decode()}]}).encode(), 200
            self.send_response(status)
            self.send_header("Content-Length", str(len(answer)))
            self.end_headers()
            self.wfile.write(answer)

        def log_message(self, *args):
            pass

    server = start(HTTPServer(("127.0.0.1", 0), Handler))
    monkeypatch.setattr(painter, "URL", f"http://127.0.0.1:{server.server_port}")
    yield calls
    server.shutdown()


def test_server_painter_uploads_references_to_edits(tmp_path, image_server, monkeypatch):
    monkeypatch.setattr(painter, "KEY", "secret")
    monkeypatch.setattr(painter, "OPTIONS", {"num_inference_steps": 4})
    for name in ("a", "b"):
        Image.new("RGB", (512, 512)).save(tmp_path / f"{name}.png")
    painter.paint(tmp_path / "tile.png", "a hill – ünïcode", refs=[tmp_path / "a.png", tmp_path / "b.png"], seed=9)
    path, fields, images, key = image_server[0]
    assert path == "/v1/images/edits"
    assert fields == {"prompt": "a hill – ünïcode", "n": "1", "size": "512x512", "seed": "9", "response_format": "b64_json", "num_inference_steps": "4"}
    assert images == [(512, 512)] * 2
    assert key == "Bearer secret"
    assert Image.open(tmp_path / "tile.png").size == (512, 512)  # 1024 from the server, shrunk
    assert "secret" not in (tmp_path / "tile.json").read_text()


def test_server_painter_sends_plain_prompts_to_generations(tmp_path, image_server, monkeypatch):
    monkeypatch.setattr(painter, "MODEL", "some-model")
    painter.paint(tmp_path / "tile.png", "a hill")
    path, fields, _, _ = image_server[0]
    assert path == "/v1/images/generations"
    assert fields["model"] == "some-model" and fields["n"] == 1


def test_server_painter_reports_errors(tmp_path, image_server):
    with pytest.raises(RuntimeError, match="400.*Invalid size"):
        painter.paint(tmp_path / "tile.png", "fail")
    with pytest.raises(ValueError, match="reference images only"):
        painter.paint(tmp_path / "tile.png", "a hill", init=__file__)


class Painted(list):
    """The prompts painted so far, and how far each painting's colours drift."""

    cast = 0


@pytest.fixture
def world(tmp_path, monkeypatch):
    """A round island in the middle of the world, with a painter that only counts."""
    folder = tmp_path / "isle"
    (folder / "maps").mkdir(parents=True)
    across = np.linspace(-1, 1, 256)
    height = (0.4 - np.hypot(across, across[:, None])).astype(np.float32)
    np.savez(folder / "fields.npz", elevation=height, weights=np.ones((1, 256, 256), np.float32))
    legend = [{"region": 0, "name": "Isle", "colour": [90, 140, 70], "colour_name": "green", "scenery": "forest", "keywords": ["a"], "documents": 1}]
    docs = [{"id": "1", "title": "Oak", "text": "t", "x": 0.55, "y": 0.45, "region": 0, "place": 0}]
    for name, value in {"world": {"id": "w", "documents": 1}, "legend": legend, "documents": docs, "places": ["Grove"]}.items():
        (folder / f"{name}.json").write_text(json.dumps(value))
    maps.terrain(height, np.ones((1, 256, 256), np.float32), [(90, 140, 70)]).save(folder / "maps" / "terrain.png")
    painted = Painted()

    def fake(out, prompt, refs, seed, size=512):
        painted.append(prompt)
        image = Image.open(refs[0]).convert("RGB")
        assert image.size == (size, size)
        cast = np.random.default_rng(seed).uniform(-1, 1, 3) * painted.cast  # a painter that drifts
        Image.fromarray(np.clip(np.asarray(image, float) + cast, 0, 255).astype(np.uint8)).save(out)
        return 1.0

    monkeypatch.setattr(atlas_module, "paint", fake)
    return folder, painted


def test_atlas_paints_land_skips_sea_and_resumes(world):
    folder, painted = world
    atlas = Atlas(folder)
    results = {tile: atlas.finish(*tile) for depth in range(3) for tile in atlas.tiles(depth)}
    assert results[2, 0, 0] == "sea" and results[2, 1, 1] == 1.0
    assert len(painted) == 2 + 4 + 4  # sea and one region, then two levels of land
    assert sum(atlas.cost(*tile) for tile in results) == len(painted)
    assert "forest" in painted[1] and "forest" not in painted[0] + painted[2]
    again = Atlas(folder)
    assert {again.finish(*tile) for tile in results} == {"kept"}


def test_assembled_regions_land_where_the_map_has_them(world, monkeypatch):
    folder, _ = world
    west = np.zeros((256, 256), np.float32)
    west[:, :128] = 1
    fields = dict(np.load(folder / "fields.npz"), weights=np.stack([west, 1 - west]))
    np.savez(folder / "fields.npz", **fields)
    red, blue = ({"region": r, "name": n, "colour": c, "colour_name": n, "scenery": n} for r, n, c in ((0, "red", [200, 40, 40]), (1, "grey", [120, 120, 120])))
    (folder / "legend.json").write_text(json.dumps([red, blue]))
    atlas = Atlas(folder)
    atlas.finish(0, 0, 0)
    land, sea = atlas_module.faithfulness(Image.open(folder / "paintings/0/0/0.png"), atlas)
    assert land > 0.9 and sea > 0.85


def test_atlas_finds_the_way_to_a_document(world):
    atlas = Atlas(world[0])
    assert [atlas.tiles(depth, atlas.find("oak")) for depth in (0, 1, 3)] == [[(0, 0, 0)], [(1, 1, 0)], [(3, 4, 3)]]
    with pytest.raises(ValueError, match="no document"):
        atlas.find("elm")


def test_finished_tiles_join_up(world):
    atlas = Atlas(world[0])
    for depth in range(2):
        for tile in atlas.tiles(depth):
            atlas.finish(*tile)
    west, east = (np.asarray(Image.open(world[0] / f"paintings/1/{x}/0.png"), int) for x in (0, 1))
    assert np.abs(west[:, -1] - east[:, 0]).mean() < 4


def test_neighbours_join_up_even_when_each_painting_has_its_own_colours(world):
    world[1].cast = 40
    atlas = Atlas(world[0])
    for depth in range(3):
        for tile in atlas.tiles(depth):
            atlas.finish(*tile)
    tiles = {(x, y): np.asarray(Image.open(world[0] / f"paintings/2/{x}/{y}.png"), float) for x in range(4) for y in range(4)}
    across = np.mean([np.abs(tiles[x, y][:, -1] - tiles[x + 1, y][:, 0]).mean() for x in range(3) for y in range(4)])
    down = np.mean([np.abs(tiles[x, y][-1] - tiles[x, y + 1][0]).mean() for x in range(4) for y in range(3)])
    inside = np.mean([np.abs(np.diff(tile, axis=1)).mean() for tile in tiles.values()])
    assert across < 2 * inside + 1 and down < 2 * inside + 1


def test_map_server_serves_only_the_map_and_caches_tiles(world):
    folder, _ = world
    Atlas(folder).finish(0, 0, 0)
    server = start(make_server(folder.parent, "127.0.0.1", 0))

    def get(path, **headers):
        return urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{server.server_port}{path}", headers=headers))

    assert b"Lorelands" in get("/").read()
    assert json.load(get("/worlds.json")) == [{"name": "isle", "tiles": 1, "documents": 1}]
    assert json.load(get("/worlds/isle/settlements.json")) == {}
    (folder / "settlements.json").write_text(json.dumps({"0": "x" * 60_000}))
    squeezed = get("/worlds/isle/settlements.json", **{"Accept-Encoding": "gzip"})
    assert squeezed.headers["Content-Encoding"] == "gzip" and len(gzip.decompress(squeezed.read())) > 60_000
    version = json.load(get("/worlds/isle/tiles/index.json"))["0/0/0"]
    assert "immutable" in get(f"/worlds/isle/tiles/0/0/0.webp?v={version}").headers["Cache-Control"]
    legend = get("/worlds/isle/legend.json")
    assert legend.headers["Cache-Control"] == "no-cache"
    with pytest.raises(urllib.error.HTTPError) as unchanged:
        get("/worlds/isle/legend.json", **{"If-None-Match": legend.headers["ETag"]})
    assert unchanged.value.code == 304
    for path in ("/worlds/isle/fields.npz", "/worlds/isle/paintings/0/0/0.png", "/worlds/../isle/world.json", "/../serve.py", "/worlds/isle/tiles/9/9/9.webp"):
        with pytest.raises(urllib.error.HTTPError) as refused:
            get(path)
        assert refused.value.code == 404
    server.shutdown()


def test_export_makes_a_static_site_cut_to_a_depth(world, tmp_path):
    folder, _ = world
    atlas = Atlas(folder)
    for depth in range(2):
        for tile in atlas.tiles(depth):
            atlas.finish(*tile)
    kept, tiles, _ = export([folder], tmp_path / "site", depth=0)
    site = tmp_path / "site"
    assert kept == ["isle"] and tiles == 1
    assert json.loads((site / "worlds.json").read_text()) == [{"name": "isle", "tiles": 1, "documents": 1}]
    assert list(json.loads((site / "worlds/isle/tiles/index.json").read_text())) == ["0/0/0"]
    assert not (site / "worlds/isle/tiles/1").exists()
    assert (site / "index.html").exists() and (site / "worlds/isle/settlements.json").read_text() == "{}"
    assert not (site / "worlds/isle/paintings").exists() and not (site / "worlds/isle/fields.npz").exists()
    with pytest.raises(ValueError, match="not empty"):
        export([folder], site)
