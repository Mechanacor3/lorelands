"""Group documents into regions, split regions into places, and pick a look for each."""

import numpy as np
from scipy.cluster.hierarchy import fcluster, linkage
from scipy.optimize import linear_sum_assignment
from sklearn.cluster import MiniBatchKMeans
from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS, CountVectorizer

from .geography import GRID, SPREAD, splat

# Each look has a colour for the map, that colour's name and scenery for the painter,
# and the kind of subject it suits.
LOOKS = [
    ("greenwood", (88, 142, 72), "green", "deep green forests, rivers and wildflower meadows", "living nature, plants, animals and ecosystems"),
    ("pattern gardens", (214, 208, 104), "yellow", "pale gold geometric fields, hedge mazes and patterned stonework", "mathematics, geometry, numbers and proofs"),
    ("old ruins", (200, 152, 84), "ochre", "ochre hills, weathered ruins and old stone roads", "history, empires, kings and ancient civilisations"),
    ("painted gardens", (186, 112, 178), "purple-pink", "purple and pink flower gardens with ornate theatres", "art, painting, music, dance and poetry"),
    ("clockwork country", (128, 146, 160), "grey", "blue-grey stone terraces with canals, windmills and workshops", "machines, computers, engineering and technology"),
    ("observatory highlands", (92, 84, 150), "indigo", "indigo crystal highlands with domed observatories", "stars, planets, space and physics"),
    ("orchard farmland", (222, 122, 78), "orange", "terracotta orchards, small farms and market villages", "food, cooking, baking and ingredients"),
    ("temple hills", (236, 222, 196), "cream", "cream limestone hills with temples and winding paths", "philosophy, religion, law and society"),
]


TREE_LIMIT = 5000


def group(vectors, regions, places):
    """Cut one merge tree twice, so every place sits inside exactly one region."""
    crowd = np.arange(len(vectors))
    if len(vectors) > TREE_LIMIT:
        # The tree needs memory for every pair, so let it merge small crowds, not documents.
        crowds = MiniBatchKMeans(TREE_LIMIT // 2, random_state=0, n_init=1, batch_size=4096).fit(vectors)
        crowd, vectors = crowds.labels_, crowds.cluster_centers_
    tree = linkage(vectors, method="ward")
    region, place = (_number(fcluster(tree, count, "maxclust")[crowd]) for count in (min(regions, len(LOOKS)), places))
    return region, place


def _number(labels):
    """Renumber from 0 without gaps."""
    return np.unique(labels, return_inverse=True)[1]


def keywords(docs, labels, count=4):
    """Return the words that set each group apart from the others."""
    text = [
        " ".join(f"{d['title']} {d['text']}" for d, g in zip(docs, labels) if g == label)
        for label in range(labels.max() + 1)
    ]
    counter = CountVectorizer(stop_words=list(ENGLISH_STOP_WORDS), token_pattern=r"[^\W\d_]{3,}")
    counts = counter.fit_transform(text).toarray().astype(float)
    share = counts / counts.sum(1, keepdims=True)
    score = share * np.log(1 + counts.sum() / len(text) / counts.sum(0))
    words = counter.get_feature_names_out()
    return [[str(words[i]) for i in np.argsort(-row, kind="stable")[:count]] for row in score]


def centres(vectors, labels):
    means = np.stack([vectors[labels == label].mean(0) for label in range(labels.max() + 1)])
    return means / np.linalg.norm(means, axis=1, keepdims=True)


def choose_looks(region_centres, look_vectors):
    """Give each region the look whose subject is closest, using each look once."""
    rows, columns = linear_sum_assignment(-region_centres @ look_vectors.T)
    return [int(column) for _, column in sorted(zip(rows, columns))]


def region_weights(xy, region, grid=GRID):
    """Return how strongly each region holds each grid cell; weights sum to 1."""
    fields = np.stack(
        [splat(xy[region == r], spread=SPREAD * 1.3, grid=grid) for r in range(region.max() + 1)]
    )
    fields = fields**2 + 1e-30
    return (fields / fields.sum(0)).astype(np.float32)
