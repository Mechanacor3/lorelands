"""Follow one point down through the zoom levels, to see what appears.

    uv run python experiments/descent.py worlds/bakeoff 0.20 0.44

Needs the bake-off's whole-world painting. Each wording paints one tile per level and
feeds it to the next, so errors add up as they would in a real world.
"""

import json
import sys
from pathlib import Path

from PIL import Image

from bakeoff import SHARPEN, STYLE, located_scenery, match_colour, sheet
from lorelands import maps
from lorelands.paint import paint

DEEPEST = 5
WORDINGS = ("sharpen", "enrich", "reveal", "coastal")
SCALE = {
    1: "forests, mountain ranges and large towns",
    2: "villages, rivers, roads and woods",
    3: "single farms, orchards, lanes and bridges",
    4: "one farmstead with its barns, garden plots, fences and a pond",
    5: "courtyards, garden beds, wells, carts, animals and tiny people",
}


def wording(name, depth, scenery):
    if name == "sharpen":
        return f"{SHARPEN} {STYLE}"
    if name == "coastal":
        return (
            "Redraw this blurry enlarged map detail as a sharp, finely detailed illustration. Keep the layout: every coastline, "
            "path and boundary stays where it is. The blue area is open sea. It stays plain empty water with nothing in it: "
            f"no land, no trees, no buildings. Only on the land, fill plain areas with small new details: {SCALE[depth]}. {STYLE}"
        )
    if name == "enrich":
        return (
            "Redraw this blurry enlarged map detail as a sharp, finely detailed illustration. Keep the layout: every coastline, "
            f"path and boundary stays where it is. Fill plain areas with small new details at this scale: {SCALE[depth]}. "
            f"The land here is {scenery}. {STYLE}"
        )
    return (
        f"Zoom in on this map. The same place seen from much lower, directly overhead, now showing {SCALE[depth]}. "
        f"Large shapes keep their position and colour, and reveal what they are made of. The land here is {scenery}. {STYLE}"
    )


def main(world, x, y):
    out = world / "descent"
    out.mkdir(exist_ok=True)
    legend = json.loads((world / "legend.json").read_text())
    start = Image.open(world / "bakeoff" / "prompts-scenery-by-place.png").convert("RGB")
    entries = []
    for name in WORDINGS:
        parent = start
        for depth in range(1, DEEPEST + 1):
            column, row = int(x * 2**depth), int(y * 2**depth)
            quarter = out / f"{name}-{depth}-input.png"
            maps.parent_quadrant(parent, column, row).save(quarter)
            scenery = located_scenery(world, legend, maps.bounds(depth, column, row))
            path = out / f"{name}-{depth}.png"
            seconds = paint(path, refs=[quarter], prompt=wording(name, depth, scenery))
            parent = match_colour(Image.open(path), Image.open(quarter), hue_reach=24, light_reach=48)
            parent.save(out / f"{name}-{depth}-matched.png")
            entries.append((f"{name}, level {depth}", parent))
            print(name, depth, seconds, flush=True)
            sheet(out / "descent.png", entries, DEEPEST)


if __name__ == "__main__":
    main(Path(sys.argv[1]), float(sys.argv[2]), float(sys.argv[3]))
