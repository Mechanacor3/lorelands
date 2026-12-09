"""Compare ways of steering the painter with a surveyed world.

    uv run lorelands survey examples/little-library.jsonl worlds/bakeoff
    uv run python experiments/bakeoff.py worlds/bakeoff root

Rounds, in order: root, prompts, child, closer, seam. Later rounds use paintings from
earlier ones. Each makes 2 to 4 real renders and reuses any it already has.
The results are in docs/bakeoff.md.
"""

import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from scipy.ndimage import binary_dilation, binary_erosion, gaussian_filter, label

from lorelands import maps
from lorelands.paint import paint

STYLE = (
    "Hand-painted fantasy atlas illustration seen from directly overhead, fine ink linework, "
    "soft watercolour. No text, no letters, no labels, no border, no compass."
)


def outlined(image, elevation):
    """Draw the planned coastline in red, to check a painting by eye."""
    land = _shrink(elevation, image.size) > 0
    pixels = np.asarray(image.convert("RGB")).copy()
    pixels[binary_dilation(land) ^ binary_erosion(land, border_value=1)] = (255, 0, 0)
    return Image.fromarray(pixels)


def region_score(image, elevation, weights, colours):
    """Share of planned land whose painted colour is closest to its own region's colour. Rough."""
    pixels = gaussian_filter(np.asarray(image.convert("RGB"), float), (10, 10, 0))
    nearest = _chroma(pixels)[..., None, :] - _chroma(np.asarray(colours, float))
    nearest = (nearest**2).sum(-1).argmin(-1)
    planned = np.stack([_shrink(w, image.size) for w in weights]).argmax(0)
    land = _shrink(elevation, image.size) > 0
    return float((nearest == planned)[land].mean())


def _chroma(rgb):
    """Colour without brightness, so light and shade do not count as a different region."""
    return rgb - rgb.mean(-1, keepdims=True)


def _shrink(field, size):
    return np.asarray(Image.fromarray(field).resize(size, Image.Resampling.BILINEAR))


def sheet(path, entries, columns):
    size, band = 512, 30
    rows = -(-len(entries) // columns)
    page = Image.new("RGB", (columns * size, rows * (size + band)), "white")
    draw = ImageDraw.Draw(page)
    for i, (title, image) in enumerate(entries):
        x, y = i % columns * size, i // columns * (size + band)
        draw.text((x + 8, y + 5), title, "black", font_size=18)
        page.paste(image.convert("RGB").resize((size, size)), (x, y + band))
    page.save(path)


COLOUR_NAMES = {
    "greenwood": "green", "pattern gardens": "yellow", "old ruins": "ochre", "painted gardens": "purple-pink",
    "clockwork country": "grey", "observatory highlands": "indigo", "orchard farmland": "orange", "temple hills": "cream",
}


def scenery(legend):
    return "; ".join(f"{COLOUR_NAMES[e['look']]} areas are {e['scenery']}" for e in legend)


def where(x, y):
    """Describe a world position in words."""
    down = "north" if y < 0.42 else "south" if y > 0.58 else ""
    across = "west" if x < 0.42 else "east" if x > 0.58 else ""
    return "-".join(part for part in (down, across) if part) or "centre"


def located_scenery(world, legend, box=(0, 0, 1, 1)):
    """Say where each region is in a tile, taking separate parts of a region one by one."""
    fields = np.load(world / "fields.npz")
    owner = np.where(fields["elevation"] > 0, fields["weights"].argmax(0), -1)
    west, north, east, south = (round(edge * owner.shape[0]) for edge in box)
    owner = owner[north:south, west:east]
    parts = []
    for entry in legend:
        pieces, count = label(owner == entry["region"])
        for piece in range(1, count + 1):
            rows, columns = np.nonzero(pieces == piece)
            if len(rows) > 0.01 * owner.size:
                spot = where(columns.mean() / owner.shape[1], rows.mean() / owner.shape[0])
                parts.append(f"{spot}: {entry['scenery']}, coloured {COLOUR_NAMES[entry['look']]}")
    return ". ".join(parts)


def compare(world, out, round_name, plan, runs, box=(0, 0, 1, 1)):
    legend = json.loads((world / "legend.json").read_text())
    fields = np.load(world / "fields.npz")
    size = fields["elevation"].shape[0]
    west, north, east, south = (round(edge * size) for edge in box)
    elevation = fields["elevation"][north:south, west:east]
    weights = fields["weights"][:, north:south, west:east]
    colours = [entry["colour"] for entry in legend]
    entries = [("start", plan)]
    for name, run in runs.items():
        path = out / f"{round_name}-{name.replace(' ', '-')}.png"
        try:
            paint(path, **run)
        except RuntimeError as error:
            print(f"{name:<24} FAILED: {error}", flush=True)
            continue
        image = Image.open(path)
        seconds = json.loads(path.with_suffix(".json").read_text())["seconds"]
        region = region_score(image, elevation, weights, colours)
        print(f"{name:<24} {seconds:>6}s   regions {region:.0%}", flush=True)
        entries.append((f"{name}: {seconds:.0f}s, regions {region:.0%}", outlined(image, elevation)))
    sheet(out / f"{round_name}.png", entries, 3)


def world_inputs(world, out):
    inputs = {}
    for name in ("terrain", "relief", "regions"):
        inputs[name] = out / f"input-{name}.png"
        maps.crop(Image.open(world / "maps" / f"{name}.png"), (0, 0, 1, 1)).save(inputs[name])
    return inputs


def root(world, out):
    """Which kind of input holds the map best?"""
    inputs = world_inputs(world, out)
    look = scenery(json.loads((world / "legend.json").read_text()))
    repaint = f"Repaint this map as a detailed illustrated fantasy world. Keep the exact coastline, sea and region layout. {look}. {STYLE}"
    compare(world, out, "root", Image.open(inputs["terrain"]), {
        "one reference": dict(refs=[inputs["terrain"]], prompt=repaint),
        "two references": dict(
            refs=[inputs["relief"], inputs["regions"]],
            prompt=f"Paint one detailed illustrated fantasy world. Image 1 gives the exact coastline and mountain heights. Image 2 gives the colour of each region. {look}. {STYLE}"),
        "repaint 0.75": dict(
            init=inputs["terrain"], strength=0.75,
            prompt=f"An illustrated fantasy island continent in a blue sea. {look}. {STYLE}"),
        "reference + repaint": dict(refs=[inputs["terrain"]], init=inputs["terrain"], strength=0.9, prompt=repaint),
    })


def prompts(world, out):
    """With one reference, which wording keeps every region in its place?"""
    inputs = world_inputs(world, out)
    legend = json.loads((world / "legend.json").read_text())
    keep = "Keep the exact coastline, and keep every region's colour exactly where it is. The sea stays deep blue to every edge."
    terrain = [inputs["terrain"]]
    compare(world, out, "prompts", Image.open(inputs["terrain"]), {
        "colours only": dict(refs=terrain, prompt=f"Repaint this map as a detailed illustrated fantasy world. {keep} {STYLE}"),
        "scenery by place": dict(refs=terrain, prompt=f"Repaint this map as a detailed illustrated fantasy world. {keep} {located_scenery(world, legend)}. {STYLE}"),
        "add detail": dict(refs=terrain, prompt=f"Add fine illustrated detail to this map without moving or recolouring anything: tiny trees, hills, fields, roads and villages, each tinted with the colour already there. {keep} {STYLE}"),
    })


CLOSER = (
    "This is a small part of a larger map, enlarged. Redraw it sharply with finer detail: individual trees, "
    "paths, fields and buildings. Keep every coastline, river, road and landmark exactly where it is, with the same colours. "
    "The picture continues past all four edges."
)


def child_inputs(world, out, x, y):
    parent = Image.open(out / "prompts-scenery-by-place.png").convert("RGB")
    quarter, terrain = out / f"input-parent-{x}{y}.png", out / f"input-terrain-{x}{y}.png"
    maps.parent_quadrant(parent, x, y).save(quarter)
    maps.crop(Image.open(world / "maps" / "terrain.png"), maps.bounds(1, x, y)).save(terrain)
    return quarter, terrain


def child(world, out):
    """Going one level deeper, what keeps the parent's geography while adding detail?"""
    quarter, terrain = child_inputs(world, out, 0, 1)
    box = maps.bounds(1, 0, 1)
    legend = json.loads((world / "legend.json").read_text())
    prompt = f"{CLOSER} {located_scenery(world, legend, box)}. {STYLE}"
    compare(world, out, "child", Image.open(quarter), {
        "parent as reference": dict(refs=[quarter], prompt=prompt),
        "parent and plan": dict(refs=[quarter, terrain], prompt=f"Redraw image 1. Image 2 shows the planned coastline and region colours. {prompt}"),
        "repaint parent 0.5": dict(init=quarter, strength=0.5, prompt=prompt),
        "reference + repaint 0.75": dict(refs=[quarter], init=quarter, strength=0.75, prompt=prompt),
    }, box)


SHARPEN = (
    "Redraw this picture as a sharp, finely detailed illustration with exactly the same composition. "
    "Every coastline, mountain, tree group and path stays in exactly the same position, at the same size and in the same colours. "
    "Open sea stays empty open sea. Only add fine detail inside the shapes that are already there."
)


def closer(world, out):
    """As child, but the prompt says nothing about what the tile contains."""
    quarter, terrain = child_inputs(world, out, 0, 1)
    compare(world, out, "closer", Image.open(quarter), {
        "sharpen": dict(refs=[quarter], prompt=f"{SHARPEN} {STYLE}"),
        "repaint 0.5": dict(init=quarter, strength=0.5, prompt=f"{SHARPEN} {STYLE}"),
        "repaint 0.25": dict(init=quarter, strength=0.25, prompt=f"{SHARPEN} {STYLE}"),
    }, maps.bounds(1, 0, 1))


def match_colour(image, parent, hue_reach=8, light_reach=32):
    """Keep the painting's detail but take its broad colours and brightness from the parent."""
    new, old = (np.asarray(i.convert("YCbCr"), float) for i in (image, parent))
    for channel, reach in enumerate((light_reach, hue_reach, hue_reach)):
        new[..., channel] += gaussian_filter(old[..., channel] - new[..., channel], reach, mode="nearest")
    return Image.fromarray(np.clip(new, 0, 255).astype(np.uint8), "YCbCr").convert("RGB")


def seam(world, out):
    """Do two neighbours join up, and can a masked repaint mend the line between them?"""
    raw, matched = Image.new("RGB", (1024, 512)), Image.new("RGB", (1024, 512))
    parents = Image.new("RGB", (1024, 512))
    for x in (0, 1):
        quarter, _ = child_inputs(world, out, x, 1)
        path = out / ("closer-sharpen.png" if x == 0 else "seam-neighbour.png")
        print(f"tile 1/{x}/1", paint(path, refs=[quarter], prompt=f"{SHARPEN} {STYLE}"), flush=True)
        parent = Image.open(quarter)
        parents.paste(parent, (512 * x, 0))
        raw.paste(Image.open(path), (512 * x, 0))
        matched.paste(match_colour(Image.open(path), parent), (512 * x, 0))

    canvas, mask = out / "input-seam.png", out / "input-seam-mask.png"
    matched.crop((256, 0, 768, 512)).save(canvas)
    strip = np.zeros((512, 512), np.uint8)
    strip[:, 208:304] = 255
    Image.fromarray(strip).save(mask)
    mended_path = out / "seam-mended.png"
    print("mend", paint(
        mended_path, init=canvas, mask=mask, strength=0.75,
        prompt=f"Continue the picture smoothly across the middle so both sides join. {STYLE}"), flush=True)
    result = Image.open(mended_path).convert("RGB")
    before, after = np.asarray(Image.open(canvas), int), np.asarray(result, int)
    change = np.abs(after - before).mean(-1)
    print(f"mean change: inside the strip {change[:, 208:304].mean():.1f}, outside it {np.delete(change, slice(208, 304), 1).mean():.1f}")
    mended = matched.copy()
    feather = Image.fromarray((gaussian_filter((strip > 0).astype(float), (0, 6)) * (strip > 0) * 255).astype(np.uint8))
    mended.paste(result, (256, 0), feather)

    page = Image.new("RGB", (2 * 1024, 2 * 542), "white")
    draw = ImageDraw.Draw(page)
    for i, (title, image) in enumerate((("parent, enlarged", parents), ("two tiles as painted", raw), ("colours matched to parent", matched), ("seam repainted", mended))):
        x, y = i % 2 * 1024, i // 2 * 542
        draw.text((x + 8, y + 5), title, "black", font_size=18)
        page.paste(image, (x, y + 30))
    page.save(out / "seam.png")


if __name__ == "__main__":
    world = Path(sys.argv[1])
    out = world / "bakeoff"
    out.mkdir(exist_ok=True)
    {"root": root, "prompts": prompts, "child": child, "closer": closer, "seam": seam}[sys.argv[2]](world, out)
