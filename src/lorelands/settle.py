"""Move a large collection into one region of a finished world.

The map, the artwork and everyone already living there stay where they are. The newcomers
are laid out by similarity, as in a survey, and that layout is poured into the region's shape.
"""

import json
import os
from pathlib import Path

import numpy as np
from scipy.ndimage import binary_erosion

from . import corpus, embed, geography, names, topics
from .atlas import Atlas

SHORE = 4  # grid cells to keep clear along the region's edge


def settle(world, region_name, corpus_path, districts=None, seed=7):
    atlas = Atlas(world)
    entry = _find_region(atlas.legend, region_name)
    region = entry["region"]
    if str(region) in atlas.settlements:
        raise ValueError(f"{entry['name']} is already settled")
    taken = {doc["id"] for doc in atlas.documents}
    docs = [doc for doc in corpus.load(corpus_path) if doc["id"] not in taken]
    districts = districts or max(3, min(60, len(docs) // 60))

    cache = Path(world) / "cache" / "embeddings"
    locals_ = [doc for doc in atlas.documents if doc["region"] == region]
    vectors = embed.embed([f"{doc['title']}. {doc['text']}" for doc in docs], cache)
    local_vectors = embed.embed([f"{doc['title']}. {doc['text']}" for doc in locals_], cache)

    room = atlas.owner == region
    inner = binary_erosion(room, iterations=SHORE)
    spots = spread(inner if inner.sum() > 100 else room, len(docs))
    homes = np.array([[doc["x"], doc["y"]] for doc in locals_])
    xy = pour(geography.place(vectors, seed), spots, vectors, local_vectors, homes)
    _, district = topics.group(vectors, 1, districts)

    titles = np.array([doc["title"] for doc in docs])
    groups = [list(titles[district == d]) for d in range(district.max() + 1)]
    if names.URL:
        called, landmarks = names.name_districts(groups, entry["name"], [e["name"] for e in atlas.legend] + atlas.places)
    else:
        called = [" ".join(words).title() for words in topics.keywords(docs, district, count=2)]
        landmarks = [""] * len(called)
    settlement = {
        "places": [
            {"name": name, "landmark": landmark, "x": _at(xy, district == d, 0), "y": _at(xy, district == d, 1)}
            for d, (name, landmark) in enumerate(zip(called, landmarks))
        ],
        "documents": [
            {**doc, "x": round(float(x), 7), "y": round(float(y), 7), "region": region, "place": int(d)}
            for doc, (x, y), d in zip(docs, xy, district)
        ],
    }
    path = Path(world) / "settlements.json"
    part = path.with_suffix(".part")
    part.write_text(json.dumps({**atlas.settlements, str(region): settlement}, ensure_ascii=False), "utf-8")
    os.replace(part, path)
    return entry["name"], settlement


def spread(room, count):
    """Return `count` evenly spaced points inside a mask, in world coordinates."""
    size = room.shape[0]
    gap = np.sqrt(room.sum() / count)
    while True:
        rows = np.arange(0, size, gap * np.sqrt(3) / 2)
        points = np.concatenate([np.column_stack([np.arange(i % 2 * gap / 2, size, gap), np.full(len(np.arange(i % 2 * gap / 2, size, gap)), y)]) for i, y in enumerate(rows)])
        points = points[room[points[:, 1].astype(int), points[:, 0].astype(int)]]
        if len(points) >= count:
            break
        gap *= 0.98
    keep = np.linspace(0, len(points) - 1, count).round().astype(int)
    wobble = np.random.default_rng(0).uniform(-0.3, 0.3, (count, 2)) * gap  # a town, not a grid
    moved = points[keep] + wobble
    inside = room[np.clip(moved[:, 1], 0, size - 1).astype(int), np.clip(moved[:, 0], 0, size - 1).astype(int)]
    return np.where(inside[:, None], moved, points[keep]) / size


def pour(layout, spots, vectors, local_vectors, homes):
    """Give every newcomer a spot so that neighbours in the layout stay neighbours.

    The layout may be turned or mirrored freely, so use the way round that puts newcomers
    closest to the most similar documents already there.
    """
    friends = np.argsort(-local_vectors @ vectors.T, axis=1)[:, :5] if len(homes) else None
    best = None
    for flip in (1, -1):
        for turn in range(4):
            angle = turn * np.pi / 2
            spin = np.array([[np.cos(angle), -np.sin(angle)], [np.sin(angle), np.cos(angle)]])
            xy = spots[halve((layout - 0.5) * [flip, 1] @ spin, spots)]
            distance = np.linalg.norm(xy[friends].mean(1) - homes, axis=1).mean() if len(homes) else 0
            if best is None or distance < best[0]:
                best = distance, xy
    return best[1]


def halve(points, spots):
    """Match two equally large sets by cutting both in half again and again.

    Quick enough for millions of points, where an ideal matching is not.
    """
    matched = np.empty(len(points), int)
    work = [(np.arange(len(points)), np.arange(len(spots)))]
    while work:
        p, s = work.pop()
        if len(p) == 1:
            matched[p[0]] = s[0]
            continue
        axis = int(np.argmax(np.ptp(spots[s], axis=0)))
        p, s = p[np.argsort(points[p, axis], kind="stable")], s[np.argsort(spots[s, axis], kind="stable")]
        middle = len(p) // 2
        work += [(p[:middle], s[:middle]), (p[middle:], s[middle:])]
    return matched


def _at(xy, members, axis):
    return round(float(np.median(xy[members, axis])), 7)


def _find_region(legend, name):
    matches = [entry for entry in legend if name.lower() in entry["name"].lower()]
    if len(matches) != 1:
        raise ValueError(f"{name!r} should match one region of: {', '.join(entry['name'] for entry in legend)}")
    return matches[0]
