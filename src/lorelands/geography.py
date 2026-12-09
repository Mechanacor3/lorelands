"""Give every document a place, then raise land where documents gather.

World coordinates run from 0 to 1, x to the east and y to the south. Every field is
one world-wide grid, so a coastline is the same at every zoom level.
"""

import numpy as np
from scipy.ndimage import gaussian_filter, map_coordinates, zoom

GRID = 1024
MARGIN = 0.16  # open sea around the outermost documents
SPREAD = 0.024  # how far one document's land reaches, in world units
LAND = 0.35  # share of the world above water, at most
ROUGHNESS = 0.35  # how much heights vary between documents
WANDER = 0.025  # how far bays and headlands push the coast, in world units; 0 gives smooth blobs


def place(vectors, seed):
    """Project vectors to 2D, keeping similar documents close together."""
    import umap  # slow to import

    xy = umap.UMAP(
        n_components=2,
        n_neighbors=min(12, len(vectors) - 1),
        min_dist=0.35,
        metric="cosine",
        random_state=seed,
        n_jobs=1,
        compatibility_layout=True,
    ).fit_transform(vectors)
    return fit_to_world(xy)


def fit_to_world(xy):
    """Scale both axes equally and centre the points inside the sea margin."""
    low, high = xy.min(0), xy.max(0)
    scale = (1 - 2 * MARGIN) / (high - low).max()
    return (0.5 + (xy - (low + high) / 2) * scale).astype(np.float64)


def splat(xy, weights=None, spread=SPREAD, grid=GRID):
    """Spread each point into a soft hill and return the summed grid."""
    field, _, _ = np.histogram2d(
        xy[:, 1], xy[:, 0], bins=grid, range=[[0, 1], [0, 1]], weights=weights
    )
    return gaussian_filter(field, spread * grid, mode="constant", truncate=6)


def elevation(xy, seed, grid=GRID):
    """Return height from -1 (deep sea) to 1 (highest peak), with the shore at 0."""
    density = splat(xy, grid=grid)
    if WANDER:
        rows, columns = np.mgrid[:grid, :grid]
        shifts = [WANDER * grid * _noise(seed + offset, grid) for offset in (1, 2)]
        density = map_coordinates(density, [rows + shifts[0], columns + shifts[1]], order=1, mode="constant")
    density = density * np.exp(ROUGHNESS * _noise(seed, grid))
    # Tightly bunched documents cannot fill the whole land share; the rest stays sea.
    shore = max(np.quantile(density, 1 - LAND), density.max() * 1e-4)
    above = np.clip((density - shore) / (density.max() - shore), 0, 1)
    below = np.clip((shore - density) / shore, 0, 1)
    return np.where(density > shore, above, -below).astype(np.float32)


def _noise(seed, grid):
    """Smooth world-wide noise: big wobbles plus smaller ones, with unit variance."""
    rng = np.random.default_rng(seed)
    total = np.zeros((grid, grid))
    for octave, cells in enumerate((8, 16, 32, 64)):
        coarse = rng.standard_normal((cells + 1, cells + 1))
        total += zoom(coarse, grid / (cells + 1), order=3, grid_mode=True, mode="nearest") / 1.6**octave
    return (total - total.mean()) / total.std()
