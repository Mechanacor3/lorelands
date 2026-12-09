"""Compare the joins between tiles painted one at a time and tiles painted with overlapping borders.

    uv run python experiments/seams.py worlds/kitchen 3 2 3

Repaints, in a copy of the world, the tiles above a 3 x 3 block at the given level (column 2,
row 3 here) and the block itself, the way `lorelands paint` now does. The world's own tiles
are the ones painted one at a time.

"Seam" is the average colour step across the lines between tiles, divided by the average
step between neighbouring pixels elsewhere. 1.0 means the joins cannot be told apart.
"""

import shutil
import sys
from pathlib import Path

import numpy as np
from PIL import Image

from bakeoff import sheet
from lorelands.atlas import Atlas

TILE = 512
BLOCK = 3


def seam_score(mosaic, block):
    pixels = np.asarray(mosaic, float)
    step_x = np.abs(np.diff(pixels, axis=1)).mean(-1)
    step_y = np.abs(np.diff(pixels, axis=0)).mean(-1)
    lines = [i * TILE - 1 for i in range(1, block)]
    across = np.concatenate([step_x[:, lines].ravel(), step_y[lines, :].ravel()])
    usual = np.concatenate([np.delete(step_x, lines, axis=1).ravel(), np.delete(step_y, lines, axis=0).ravel()])
    return across.mean() / usual.mean()


def copy_world(folder, out):
    """A copy with the world's data and its whole-world painting, but no closer tiles."""
    out.mkdir(parents=True, exist_ok=True)
    for name in ("world.json", "legend.json", "fields.npz", "places.json", "documents.json", "settlements.json", "maps"):
        source = folder / name
        if source.exists() and not (out / name).exists():
            (shutil.copytree if source.is_dir() else shutil.copy)(source, out / name)
    for name in ("paintings/whole.png", "paintings/0/0/0.png"):
        (out / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(folder / name, out / name)
    return out


def mosaic(folder, depth, x0, y0, count):
    page = Image.new("RGB", (count * TILE, count * TILE))
    for i in range(count):
        for j in range(count):
            page.paste(Image.open(folder / "paintings" / f"{depth}/{x0 + i}/{y0 + j}.png").convert("RGB"), (i * TILE, j * TILE))
    return page


def main(folder, depth, x0, y0):
    out = copy_world(folder, Path("worlds/experiments/seams") / f"{folder.name}-world")
    atlas = Atlas(out)
    for level in range(1, depth + 1):
        shift = depth - level
        columns = range(x0 >> shift, ((x0 + BLOCK - 1) >> shift) + 1)
        rows = range(y0 >> shift, ((y0 + BLOCK - 1) >> shift) + 1)
        for y in rows:
            for x in columns:
                how = atlas.finish(level, x, y)
                print(f"{level}/{x}/{y} {how if isinstance(how, str) else f'{how:.0f}s'}", flush=True)
    entries = []
    for level in range(2, depth + 1):
        shift = depth - level
        x, y, count = x0 >> shift, y0 >> shift, ((x0 + BLOCK - 1) >> shift) - (x0 >> shift) + 1
        for name, source in (("one at a time", folder), ("overlapping", out)):
            image = mosaic(source, level, x, y, count)
            score = seam_score(image, count)
            print(f"level {level}, {name}: seam {score:.2f}", flush=True)
            image.save(out / f"{name.replace(' ', '-')}-{level}.png")
            entries.append((f"level {level}, {name}: seam {score:.2f}", image))
    sheet(out / "sheet.png", entries, 2)


if __name__ == "__main__":
    main(Path(sys.argv[1]), *map(int, sys.argv[2:5]))
