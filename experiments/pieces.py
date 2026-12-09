"""Paint a world one region at a time, then assemble the pieces by the map.

    uv run python experiments/pieces.py worlds/kitchen
"""

import sys
from pathlib import Path

import numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter

from bakeoff import sheet
from lorelands import maps
from lorelands.atlas import SHARPEN, STYLE, Atlas, faithfulness
from lorelands.paint import paint

BLANK = np.array([238, 232, 218])

for folder in map(Path, sys.argv[1:]):
    atlas = Atlas(folder)
    out = Path("worlds/experiments/pieces") / folder.name
    out.mkdir(parents=True, exist_ok=True)
    terrain = np.asarray(Image.open(folder / "maps" / "terrain.png").convert("RGB"), float)
    entries, layers, masks = [], [], []
    for entry in atlas.legend:
        mine = atlas.owner == entry["region"]
        others = (atlas.owner >= 0) & ~mine
        plan = Image.fromarray(np.where(others[..., None], BLANK, terrain).astype(np.uint8))
        reference = out / f"{entry['region']}-input.png"
        plan.resize((512, 512), Image.Resampling.BICUBIC).save(reference)
        path = out / f"{entry['region']}.png"
        seconds = paint(
            path, refs=[reference], seed=1,
            prompt=f"Repaint this map as a detailed illustrated fantasy world. Only the {entry['colour_name']} area is drawn: fill all of it with "
            f"{entry['scenery']}. Everything there stays mostly {entry['colour_name']}. The pale area stays blank empty paper. "
            f"Keep the exact coastline. The sea stays deep blue. {STYLE}",
        )
        image = Image.open(path).convert("RGB")
        layers.append(np.asarray(image, float))
        soft = gaussian_filter(mine.astype(float), 3)
        masks.append(np.asarray(Image.fromarray(soft.astype(np.float32)).resize((512, 512), Image.Resampling.BILINEAR)))
        entries.append((f"{entry['name']}, {seconds:.0f}s", image))
        print(folder.name, entry["name"], seconds, flush=True)
    sea = np.asarray(Image.fromarray(gaussian_filter((atlas.owner < 0).astype(float), 3).astype(np.float32)).resize((512, 512)))
    masks.append(sea)
    layers.append(np.median(np.stack(layers), axis=0))  # the sea they mostly agree on
    weights = np.stack(masks)[..., None]
    whole = Image.fromarray(((np.stack(layers) * weights).sum(0) / weights.sum(0)).astype(np.uint8))
    whole.save(out / "assembled.png")
    paint(out / "blended.png", f"{SHARPEN} {STYLE}", refs=[out / "assembled.png"], seed=1)
    blended = maps.match_colour(Image.open(out / "blended.png").convert("RGB"), whole, 8, 32)
    blended.save(out / "finished.png")
    for name, image in (("assembled", whole), ("blended", Image.open(out / "blended.png").convert("RGB")), ("blended, colours matched", blended)):
        land, water = faithfulness(image, atlas)
        print(f"{folder.name} {name}: land {land:.0%}, sea {water:.0%}", flush=True)
        entries.append((f"{name}: land {land:.0%}, sea {water:.0%}", image))
    entries.append(("the map", Image.open(folder / "maps" / "terrain.png")))
    sheet(out / "sheet.png", entries, 4)
