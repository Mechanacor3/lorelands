import json

import numpy as np
import pytest
from PIL import Image

from lorelands import corpus, geography, maps, names, settle, topics
from lorelands import paint as painter
from lorelands.survey import survey


def clusters(count=4, each=12, seed=0):
    rng = np.random.default_rng(seed)
    middles = np.repeat(np.eye(count, 16), each, axis=0)
    vectors = middles + rng.normal(0, 0.05, (count * each, 16))
    return vectors / np.linalg.norm(vectors, axis=1, keepdims=True), np.repeat(np.arange(count), each)


def write_corpus(path, docs):
    path.write_text("\n".join(json.dumps(doc) for doc in docs))
    return path


def test_example_corpus_is_valid():
    assert len(corpus.load("examples/little-library.jsonl")) == 86


def test_corpus_rejects_duplicates_and_gaps(tmp_path):
    docs = [{"id": str(i), "title": "t", "text": "x"} for i in range(12)]
    with pytest.raises(ValueError, match="duplicate id"):
        corpus.load(write_corpus(tmp_path / "a", [*docs, docs[0]]))
    with pytest.raises(ValueError, match="missing 'text'"):
        corpus.load(write_corpus(tmp_path / "b", [*docs, {"id": "z", "title": "t"}]))


def test_world_keeps_proportions_and_sea_margin():
    xy = geography.fit_to_world(np.array([[0.0, 0.0], [10.0, 0.0], [10.0, 5.0]]))
    width, height = np.ptp(xy, axis=0)
    assert width == pytest.approx(2 * height)
    assert xy.min() >= geography.MARGIN - 1e-9 and xy.max() <= 1 - geography.MARGIN + 1e-9


def test_land_rises_where_documents_are():
    xy = np.array([[0.75, 0.25]] * 20)  # north-east
    height = geography.elevation(xy, seed=1, grid=256)
    assert height[64, 192] > 0
    assert height[192, 64] < 0
    assert np.isfinite(height).all()
    assert np.array_equal(height, geography.elevation(xy, seed=1, grid=256))


def test_spread_out_documents_fill_the_land_share():
    xy = np.random.default_rng(0).uniform(0.16, 0.84, (200, 2))
    assert (geography.elevation(xy, seed=1, grid=256) > 0).mean() == pytest.approx(geography.LAND, abs=0.01)


def test_every_place_is_inside_one_region():
    vectors, truth = clusters()
    region, place = topics.group(vectors, regions=4, places=9)
    for p in np.unique(place):
        assert len(set(region[place == p])) == 1
    for t in np.unique(truth):
        assert len(set(region[truth == t])) == 1


def test_region_weights_sum_to_one_everywhere():
    xy = np.random.default_rng(0).uniform(0.2, 0.8, (30, 2))
    weights = topics.region_weights(xy, np.arange(30) % 3, grid=128)
    assert np.allclose(weights.sum(0), 1)


def test_looks_are_matched_by_subject_and_used_once():
    assert topics.choose_looks(np.eye(5)[[3, 0, 4]], np.eye(5)) == [3, 0, 4]


def test_tiles_run_east_and_south():
    assert maps.bounds(0, 0, 0) == (0, 0, 1, 1)
    assert maps.bounds(1, 1, 0) == (0.5, 0, 1, 0.5)  # north-east
    with pytest.raises(ValueError):
        maps.bounds(1, 2, 0)


def test_child_gets_its_own_quarter_of_the_parent():
    colours = {(0, 0): (255, 0, 0), (1, 0): (0, 255, 0), (0, 1): (0, 0, 255), (1, 1): (255, 255, 0)}
    parent = Image.new("RGB", (512, 512))
    for (x, y), colour in colours.items():
        parent.paste(colour, (256 * x, 256 * y, 256 * x + 256, 256 * y + 256))
    for (x, y), colour in colours.items():
        quarter = maps.parent_quadrant(parent, x + 4, y + 6)  # only odd or even matters
        assert quarter.size == (512, 512)
        assert quarter.getpixel((20, 20)) == quarter.getpixel((491, 491)) == colour


def test_painter_reuses_a_finished_tile_and_repaints_a_changed_one(tmp_path, monkeypatch):
    fake = tmp_path / "imagegen"
    fake.write_text(
        "#!/usr/bin/env python3\nimport shutil, sys\n"
        f"open({str(tmp_path / 'calls')!r}, 'a').write('x')\n"
        f"shutil.copy({str(tmp_path / 'blank.png')!r}, sys.argv[sys.argv.index('--out') + 1])\n"
    )
    fake.chmod(0o755)
    Image.new("RGB", (512, 512)).save(tmp_path / "blank.png")
    monkeypatch.setattr(painter, "COMMAND", str(fake))
    for prompt in ("a hill", "a hill", "a lake"):
        painter.paint(tmp_path / "tile.png", prompt)
    assert (tmp_path / "calls").read_text() == "xx"


def test_painter_reports_failure_and_leaves_no_tile(tmp_path, monkeypatch):
    monkeypatch.setattr(painter, "COMMAND", "false")
    with pytest.raises(RuntimeError, match="failed"):
        painter.paint(tmp_path / "tile.png", "a hill")
    assert not (tmp_path / "tile.png").exists()


def test_survey_never_overwrites_a_world(tmp_path):
    (tmp_path / "world.json").write_text("{}")
    with pytest.raises(FileExistsError):
        survey("examples/little-library.jsonl", tmp_path)


def test_freshest_name_avoids_worn_out_words_and_lookalikes():
    used = ["Goblin Hollow", "Cheese Hollow", "Cheeseland"]
    assert names.freshest(["Vampire Hollow", "Vampire Gate"], used) == "Vampire Gate"
    assert names.freshest(["Cheeselands", "Brie Ridge"], used) == "Brie Ridge"
    assert names.freshest(["First", "Second"], []) == "First"


def test_scenery_keeps_its_region_colour(monkeypatch):
    answer = {"names": ["Cheese Vale", "Bread Moor"], "land": "Crimson rolling hills", "buildings": "Barns", "landmark": "a Giant Wheel"}
    monkeypatch.setattr(names, "_ask", lambda prompt, fields: answer)
    legend = [{"colour_name": "indigo"}, {"colour_name": "cream"}]
    names.name_regions(legend, [["Brie"], ["Naan"]])
    assert [entry["name"] for entry in legend] == ["Cheese Vale", "Bread Moor"]
    assert legend[0]["scenery"] == "indigo rolling hills, barns and a giant wheel"


def test_scenery_is_cut_to_one_whole_thing():
    assert names._tidy("wooden huts, stone watchtowers, and beehive h", 45) == "wooden huts"
    assert names._tidy("giant tree with glowing sap and a long beehi", 44) == "giant tree with glowing sap and a long"
    assert names._tidy("domed stone observatories", 45) == "domed stone observatories"


def test_newcomers_fill_a_region_and_keep_their_neighbours():
    room = np.zeros((200, 200), bool)
    room[20:80, 100:190] = True
    spots = settle.spread(room, 400)
    assert len(spots) == 400
    assert room[(spots[:, 1] * 200).astype(int), (spots[:, 0] * 200).astype(int)].all()

    layout = np.random.default_rng(0).uniform(0, 1, (400, 2))
    matched = settle.halve(layout, spots)
    assert sorted(matched) == list(range(400))
    xy = spots[matched]
    near = np.argsort(np.linalg.norm(layout[:, None] - layout, axis=2), axis=1)[:, 1]
    assert np.linalg.norm(xy - xy[near], axis=1).mean() < 0.25 * np.linalg.norm(xy[:, None] - xy, axis=2).mean()


def test_large_collections_still_nest_places_in_regions(monkeypatch):
    monkeypatch.setattr(topics, "TREE_LIMIT", 60)
    vectors, _ = clusters(count=4, each=50)
    region, place = topics.group(vectors, regions=4, places=10)
    assert len(region) == 200 and len(set(region)) == 4
    assert all(len(set(region[place == p])) == 1 for p in set(place))
