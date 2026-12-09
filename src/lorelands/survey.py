"""Phase 1: turn documents into a fixed world. No artwork is made here."""

import hashlib
import json
from pathlib import Path

import numpy as np

from . import corpus, embed, geography, maps, topics


def survey(corpus_path, world, regions=7, places=None, seed=7):
    world = Path(world)
    if (world / "world.json").exists():
        raise FileExistsError(f"{world} already holds a world. Worlds are never changed; choose a new folder.")
    docs = corpus.load(corpus_path)
    places = places or max(regions, len(docs) // 5)

    cache = world / "cache" / "embeddings"
    vectors = embed.embed([f"{doc['title']}. {doc['text']}" for doc in docs], cache)
    looks = embed.embed([look[3] for look in topics.LOOKS], cache)

    xy = geography.place(vectors, seed)
    height = geography.elevation(xy, seed)
    region, place = topics.group(vectors, regions, places)
    weights = topics.region_weights(xy, region)
    chosen = [topics.LOOKS[i] for i in topics.choose_looks(topics.centres(vectors, region), looks)]
    region_words = topics.keywords(docs, region)
    place_words = topics.keywords(docs, place, count=2)

    legend = [
        {
            "region": r,
            "keywords": region_words[r],
            "look": name,
            "colour": colour,
            "scenery": scenery,
            "documents": int((region == r).sum()),
        }
        for r, (name, colour, scenery, _) in enumerate(chosen)
    ]
    located = [
        {**doc, "x": round(float(x), 6), "y": round(float(y), 6), "region": int(r), "place": int(p)}
        for doc, (x, y), r, p in zip(docs, xy, region, place)
    ]
    settings = {"regions": regions, "places": places, "seed": seed, "embedding_model": embed.MODEL}
    identity = hashlib.sha256(json.dumps([settings, located, legend], sort_keys=True).encode())

    world.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(world / "fields.npz", elevation=height, weights=weights)
    _write(world / "legend.json", legend)
    _write(world / "places.json", [" ".join(words) for words in place_words])
    _write(world / "documents.json", located)
    _write(world / "world.json", {"id": identity.hexdigest()[:12], "documents": len(docs), **settings})

    colours = [entry["colour"] for entry in legend]
    folder = world / "maps"
    folder.mkdir(exist_ok=True)
    terrain = maps.terrain(height, weights, colours)
    terrain.save(folder / "terrain.png")
    maps.relief(height).save(folder / "relief.png")
    maps.regions(height, weights, colours).save(folder / "regions.png")
    names = [" ".join(words) for words in place_words]
    maps.labelled(terrain, xy, docs, place, names).save(folder / "labelled.png")

    cells = np.minimum((xy * geography.GRID).astype(int), geography.GRID - 1)
    ashore = float((height[cells[:, 1], cells[:, 0]] > 0).mean())
    return legend, ashore


def _write(path, value):
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", "utf-8")
