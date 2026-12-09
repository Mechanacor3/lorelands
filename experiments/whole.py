"""Compare wordings for the whole-world painting, with several seeds each.

    uv run python experiments/whole.py worlds/kitchen worlds/machine-room

Scores count pixels whose colour is closest to what the map has there, sea included.
"""

import sys
from pathlib import Path

from PIL import Image

from bakeoff import sheet
from lorelands.atlas import STYLE, WHOLE, Atlas, faithfulness
from lorelands.paint import paint

SEEDS = (1, 2, 3)


def wordings(atlas):
    parts = atlas.parts(0, 0, 0)
    by_place = ". ".join(f"{spot}: {e['scenery']}, coloured {e['colour_name']}" for spot, e in parts)
    by_colour = " ".join(f"The {e['colour_name']} area in the {spot} stays {e['colour_name']} and has {e['scenery']}." for spot, e in parts)
    things = "; ".join(f"on the {e['colour_name']} area, {e['scenery'].split(', ', 1)[1]}" for e in {e["region"]: e for _, e in parts}.values())
    return {
        "by place": f"{WHOLE} {by_place}. {STYLE}",
        "by colour": f"{WHOLE} {by_colour} {STYLE}",
        "few things": f"{WHOLE} Do not swap or recolour any area. Draw small things on top of the existing colours: {things}. {STYLE}",
    }


for folder in map(Path, sys.argv[1:]):
    atlas = Atlas(folder)
    out = Path("worlds/experiments/whole") / folder.name
    out.mkdir(parents=True, exist_ok=True)
    reference = out / "input.png"
    Image.open(folder / "maps" / "terrain.png").resize((512, 512), Image.Resampling.BICUBIC).save(reference)
    entries = []
    for name, prompt in wordings(atlas).items():
        for seed in SEEDS:
            path = out / f"{name.replace(' ', '-')}-{seed}.png"
            paint(path, prompt, refs=[reference], seed=seed)
            image = Image.open(path).convert("RGB")
            land, sea = faithfulness(image, atlas)
            print(f"{folder.name:<14} {name:<11} seed {seed}   land {land:.0%}   sea {sea:.0%}", flush=True)
            entries.append((f"{name} {seed}: land {land:.0%}, sea {sea:.0%}", image))
            sheet(out / "sheet.png", entries, 3)
