"""Phase 2: paint a surveyed world, from the whole of it down to its smallest corners.

Every tile is painted from the enlarged quarter of its parent, so the finished parent must
exist first. Finished tiles are kept, and a stopped run carries on where it left off.
"""

import hashlib
import json
import os
from pathlib import Path

import numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter, label

from . import maps
from .paint import paint

STYLE = (
    "Hand-painted fantasy atlas illustration seen from directly overhead, fine ink linework, "
    "soft watercolour. No text, no letters, no labels, no border, no compass."
)
WHOLE = (
    "Repaint this map as a detailed illustrated fantasy world. Keep the exact coastline, and keep every region's colour "
    "exactly where it is. The sea stays deep blue to every edge."
)
SEA_COLOUR = (40, 92, 150)
# A region is painted again, with another seed, while more of it than this comes out as water.
DRY_ENOUGH = 0.04
TRIES = 3
SHARPEN = (
    "Redraw this picture as a sharp, finely detailed illustration with exactly the same composition. "
    "Every coastline, mountain, tree group and path stays in exactly the same position, at the same size and in the same colours. "
    "Open sea stays empty open sea. Only add fine detail inside the shapes that are already there."
)
ENRICH = (
    "Redraw this blurry enlarged map detail as a sharp, finely detailed illustration. "
    "Keep the layout: every coastline, path and boundary stays where it is."
)
SEA = (
    "The blue area is open sea. It stays plain empty water with nothing in it: no land, no trees, no buildings. "
    "Only on the land, fill"
)
# Tiles are painted with a border an eighth of their width on every side, which overlaps
# their neighbours. Within it, colours follow finished neighbours rather than the blurry parent.
BORDER = 64
FRAME = 512 + 2 * BORDER
PARENT_TRUST = 0.1
# What a painter would newly notice at each level.
NOTICE = {
    2: "hamlets, lanes, streams and small woods",
    3: "single farms, orchards, lanes and bridges",
    4: "one or two farmsteads with barns, garden plots, fences and a pond",
    5: "courtyards, garden beds, wells, carts, animals and tiny people",
}


class Atlas:
    def __init__(self, folder):
        self.folder = Path(folder)
        self.world = _read(self.folder / "world.json")
        self.legend = _read(self.folder / "legend.json")
        fields = np.load(self.folder / "fields.npz")
        self.elevation = fields["elevation"]
        self.owner = np.where(self.elevation > 0, fields["weights"].argmax(0), -1)
        self.places = _read(self.folder / "places.json")
        self.documents = _read(self.folder / "documents.json")
        settled = self.folder / "settlements.json"
        self.settlements = _read(settled) if settled.exists() else {}
        for settlement in self.settlements.values():
            self.documents = self.documents + settlement["documents"]
        self.points = np.array([[doc["x"], doc["y"]] for doc in self.documents])
        self.index_file = self.folder / "tiles" / "index.json"
        self.index = _read(self.index_file) if self.index_file.exists() else {}

    def tiles(self, depth, towards=None):
        """List the tiles of one level, or only the one that holds a point."""
        side = 2**depth
        if towards:
            return [(depth, int(towards[0] * side), int(towards[1] * side))]
        return [(depth, x, y) for y in range(side) for x in range(side)]

    def find(self, title):
        """Return where a document is."""
        docs = self.documents
        matches = [d for d in docs if title.lower() == d["title"].lower()] or [d for d in docs if title.lower() in d["title"].lower()]
        if not matches:
            raise ValueError(f"no document in {self.folder} has a title like {title!r}")
        return matches[0]["x"], matches[0]["y"]

    def crowd(self, depth, x, y):
        """Count the documents in a tile."""
        west, north, east, south = maps.bounds(depth, x, y)
        across, down = self.points.T
        return int(((across >= west) & (across < east) & (down >= north) & (down < south)).sum())

    def is_sea(self, depth, x, y):
        return not (self._cut(self.elevation, depth, x, y, margin=0.04) > 0).any()

    def cost(self, depth, x, y):
        """Count the paintings a missing tile needs."""
        if depth == 0:
            return 1 + len(self.legend)
        return 0 if self.is_sea(depth, x, y) else 1

    def finish(self, depth, x, y):
        """Make one tile if it is missing. Return the seconds spent painting, or 'kept' or 'sea'."""
        key = f"{depth}/{x}/{y}"
        if key in self.index:
            return "kept"
        master = self.folder / "paintings" / f"{key}.png"
        master.parent.mkdir(parents=True, exist_ok=True)
        if depth == 0:
            how = self.assemble()
            finished = Image.open(self.whole).resize((maps.TILE, maps.TILE), Image.Resampling.LANCZOS)
        else:
            how, finished = self._paint_with_border(depth, x, y, master)
        finished.save(master)
        self._publish(key, finished)
        return how

    def _paint_with_border(self, depth, x, y, master):
        """Paint a tile with a border that overlaps its neighbours, then fade into the finished ones.

        The reference shows the parent, enlarged, with any finished neighbours on top. The
        painting is kept whole, border and all, for the neighbours still to come.
        """
        reference, trust, finished = self._frame_reference(depth, x, y)
        reference_path = master.with_name(f"{y}-reference.png")
        reference.save(reference_path)
        if self.is_sea(depth, x, y):
            how, frame = "sea", reference
        else:
            raw = master.with_name(f"{y}-raw.png")
            how = paint(raw, self.prompt(depth, x, y), refs=[reference_path], seed=self._seed(f"{depth}/{x}/{y}"), size=FRAME)
            # Close up, new things need room for colours of their own.
            reach = (8, 32) if depth == 1 else (24, 48)
            frame = maps.match_colour(Image.open(raw).convert("RGB"), reference, *reach, trust=trust)
        frame.save(master.with_name(f"{y}-frame.png"))
        return how, Image.fromarray(np.clip(_blend(np.asarray(frame, float), finished), 0, 255).astype(np.uint8))

    def _frame_reference(self, depth, x, y):
        """Return the reference for a tile and its border, how far to trust each pixel, and the finished neighbours."""
        west, north, east, south = maps.bounds(depth, x, y)
        reach = (east - west) * BORDER / maps.TILE
        box = (west - reach, north - reach, east + reach, south + reach)
        parent = np.asarray(self._level_view(depth - 1, box, FRAME), float)
        finished = {}
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                path = self.folder / "paintings" / f"{depth}/{x + dx}/{y + dy}-frame.png"
                if (dx or dy) and path.exists():
                    finished[dx, dy] = np.asarray(Image.open(path).convert("RGB"), float)
        # Neighbours fade into the parent across their borders, so the reference has no hard edges.
        reference, share = _mix(parent, finished, np.arange(FRAME) + 0.5)
        trust = PARENT_TRUST + (1 - PARENT_TRUST) * share
        return Image.fromarray(reference.astype(np.uint8)), trust, finished

    def _level_view(self, depth, box, size):
        """Draw a world box as one level's paintings show it, using coarser ones where a tile is missing."""
        if depth == 0:
            return _crop_with_sea(Image.open(self.whole).convert("RGB"), box, size)
        side = 2**depth
        first = [max(0, int(np.floor(edge * side))) for edge in box[:2]]
        last = [min(side - 1, int(np.ceil(edge * side)) - 1) for edge in box[2:]]
        canvas = Image.new("RGB", ((last[0] - first[0] + 1) * maps.TILE, (last[1] - first[1] + 1) * maps.TILE))
        for tx in range(first[0], last[0] + 1):
            for ty in range(first[1], last[1] + 1):
                canvas.paste(self._tile_or_ancestor(depth, tx, ty), ((tx - first[0]) * maps.TILE, (ty - first[1]) * maps.TILE))
        span = (first[0] / side, first[1] / side, (last[0] + 1) / side, (last[1] + 1) / side)
        inside = tuple((edge - span[i % 2]) / (span[2 + i % 2] - span[i % 2]) for i, edge in enumerate(box))
        return _crop_with_sea(canvas, inside, size)

    def _tile_or_ancestor(self, depth, x, y):
        for up in range(depth + 1):
            path = self.folder / "paintings" / f"{depth - up}/{x >> up}/{y >> up}.png"
            if path.exists():
                part = 1 / 2**up
                left, top = (x % 2**up) * part, (y % 2**up) * part
                return maps.crop(Image.open(path).convert("RGB"), (left, top, left + part, top + part))
        return maps.crop(Image.open(self.whole).convert("RGB"), maps.bounds(depth, x, y))

    def assemble(self):
        """Paint the sea and each region on its own, then lay the pieces out by the map.

        A small model asked for eight kinds of scenery at once puts them in the wrong places.
        """
        pieces = self.folder / "paintings" / "pieces"
        pieces.mkdir(parents=True, exist_ok=True)
        terrain = Image.open(self.folder / "maps" / "terrain.png").convert("RGB")
        size = 2 * maps.TILE

        maps.crop(terrain, (0, 0, 1, 1)).save(pieces / "sea-reference.png")
        seconds = paint(pieces / "sea-raw.png", f"{WHOLE} {STYLE}", refs=[pieces / "sea-reference.png"], seed=self._seed("sea"))
        layers = [np.asarray(Image.open(pieces / "sea-raw.png").convert("RGB").resize((size, size), Image.Resampling.BICUBIC), float)]
        masks = [self._mask(self.owner < 0, size)]
        for entry in self.legend:
            name, box = entry["region"], self._close_up(entry["region"])
            reference = pieces / f"{name}-reference.png"
            maps.crop(self._all_land_as(entry), box).save(reference)
            cells = [slice(round(low * len(self.owner)), round(high * len(self.owner))) for low, high in ((box[1], box[3]), (box[0], box[2]))]
            inside = self.owner[tuple(cells)]
            land = f"The land is all {entry['colour_name']} country: cover it with {entry['scenery']}."
            if (inside < 0).mean() > 0.01:
                wording = f"Repaint this map as a detailed illustrated fantasy land. Keep the exact coastline. {land} The sea stays deep blue to every edge."
            else:
                # Any mention of a coast or the sea makes the painter add one.
                wording = f"Repaint this ground as a detailed illustrated fantasy countryside that fills the whole picture and runs past every edge. {land}"
            tries = []
            for attempt in range(TRIES):
                raw = pieces / f"{name}-{attempt}.png"
                seconds += paint(raw, f"{wording} {STYLE}", refs=[reference], seed=self._seed(f"region {name} {attempt}"))
                tries.append((flooded(Image.open(raw), inside == name, entry["colour"]), raw))
                if tries[-1][0] < DRY_ENOUGH:
                    break
            raw = min(tries)[1]
            left, top, right, bottom = (round(edge * size) for edge in box)
            layer = np.zeros((size, size, 3))
            layer[top:bottom, left:right] = Image.open(raw).convert("RGB").resize((right - left, bottom - top), Image.Resampling.LANCZOS)
            layers.append(layer)
            masks.append(self._mask(self.owner == name, size))
        weights = np.stack(masks)[..., None]
        whole = (np.stack(layers) * weights).sum(0) / weights.sum(0)
        Image.fromarray(np.clip(whole, 0, 255).astype(np.uint8)).save(self.whole)
        return seconds

    @property
    def whole(self):
        return self.folder / "paintings" / "whole.png"

    def _close_up(self, region):
        """Return a square box around a region, with a little of its surroundings."""
        rows, columns = np.nonzero(self.owner == region)
        size = self.owner.shape[0]
        side = min(1.0, max(0.2, 1.15 * max(np.ptp(rows), np.ptp(columns)) / size))
        west = np.clip((columns.min() + columns.max()) / 2 / size - side / 2, 0, 1 - side)
        north = np.clip((rows.min() + rows.max()) / 2 / size - side / 2, 0, 1 - side)
        return float(west), float(north), float(west + side), float(north + side)

    def _all_land_as(self, entry):
        """Draw the map as if the whole land belonged to one region."""
        everywhere = np.ones((1, *self.elevation.shape), np.float32)
        return maps.terrain(self.elevation, everywhere, [entry["colour"]])

    def _mask(self, cells, size):
        soft = gaussian_filter(cells.astype(np.float32), 2)
        return np.asarray(Image.fromarray(soft).resize((size, size), Image.Resampling.BILINEAR)) + 1e-6 * np.asarray(
            Image.fromarray(cells.astype(np.float32)).resize((size, size), Image.Resampling.NEAREST)
        )

    def prompt(self, depth, x, y):
        """Choose the wording that did best in docs/bakeoff.md for this kind of tile."""
        if depth == 1:
            return f"{SHARPEN} {STYLE}"
        notice = NOTICE[min(depth, max(NOTICE))]
        if (self._cut(self.elevation, depth, x, y) <= 0).mean() > 0.01:
            # Saying where scenery goes makes the painter build out over the water, so only name it.
            owner = self._cut(self.owner, depth, x, y)
            kinds = [e["scenery"] for e in self.legend if (owner == e["region"]).mean() > 0.05]
            return f"{ENRICH} {SEA} plain areas with small new details: {notice}. The land has {'; '.join(kinds) or 'a bare shore'}. {STYLE}"
        landmarks = self.landmarks(depth, x, y)
        return f"{ENRICH} Fill plain areas with small new details at this scale: {notice}.{landmarks} The land here is {self.scenery(depth, x, y)}. {STYLE}"

    def landmarks(self, depth, x, y):
        """Name the landmarks of settled districts whose middle is in this tile."""
        west, north, east, south = maps.bounds(depth, x, y)
        found = [
            f"{_where((place['x'] - west) / (east - west), (place['y'] - north) / (south - north))}: {place['landmark']}"
            for settlement in self.settlements.values()
            for place in settlement["places"]
            if place["landmark"] and west <= place["x"] < east and north <= place["y"] < south
        ]
        return f" Add these landmarks, small enough to fit in: {'; '.join(found[:4])}." if found else ""

    def scenery(self, depth, x, y):
        """Say what is where in a tile."""
        return ". ".join(f"{spot}: {entry['scenery']}, coloured {entry['colour_name']}" for spot, entry in self.parts(depth, x, y))

    def parts(self, depth, x, y):
        """List each region in a tile with its position, taking separate parts of a region one by one."""
        owner = self._cut(self.owner, depth, x, y)
        parts = []
        for entry in self.legend:
            pieces, count = label(owner == entry["region"])
            for piece in range(1, count + 1):
                rows, columns = np.nonzero(pieces == piece)
                if len(rows) > 0.01 * owner.size:
                    parts.append((_where(columns.mean() / owner.shape[1], rows.mean() / owner.shape[0]), entry))
        return parts

    def _cut(self, field, depth, x, y, margin=0.0):
        """Return a tile's part of a world-wide grid, with a margin given in tile widths."""
        size = field.shape[0]
        west, north, east, south = maps.bounds(depth, x, y)
        extra = margin * (east - west)
        low = [max(0, int(np.floor((edge - extra) * size))) for edge in (north, west)]
        high = [min(size, int(np.ceil((edge + extra) * size))) for edge in (south, east)]
        return field[low[0] : high[0], low[1] : high[1]]

    def _seed(self, key):
        return int(hashlib.sha256(f"{self.world['id']}/{key}".encode()).hexdigest()[:7], 16)

    def _publish(self, key, image):
        """Write the small copy the browser loads, then list it under a hash of its content."""
        tile = self.folder / "tiles" / f"{key}.webp"
        tile.parent.mkdir(parents=True, exist_ok=True)
        image.save(tile, quality=88, method=6)
        self.index[key] = hashlib.sha256(tile.read_bytes()).hexdigest()[:12]
        part = self.index_file.with_suffix(".part")
        part.write_text(json.dumps(self.index))
        os.replace(part, self.index_file)


def faithfulness(image, atlas):
    """Return the shares of planned land and planned sea that were painted as planned.

    Each pixel is judged by the closest colour, sea or region, after blurring away detail.
    """
    planned = _stretch(atlas.owner, image.size[0])
    right = _closest(image, [SEA_COLOUR, *(entry["colour"] for entry in atlas.legend)], 8) - 1 == planned
    return float(right[planned >= 0].mean()), float(right[planned < 0].mean())


def flooded(image, region, colour):
    """Return the share of a region that was painted as water."""
    return float((_closest(image, [SEA_COLOUR, colour], 4) == 0)[_stretch(region, image.size[0])].mean())


def _closest(image, colours, blur):
    """Return which of the colours each pixel is closest to, after blurring away detail."""
    pixels = gaussian_filter(np.asarray(image.convert("RGB"), float), (blur, blur, 0))
    # Compare colour apart from brightness, with brightness counting a little.
    flat = lambda rgb: np.concatenate([rgb - rgb.mean(-1, keepdims=True), 0.3 * rgb.mean(-1, keepdims=True)], -1)
    return ((flat(pixels)[..., None, :] - flat(np.array(colours, float))) ** 2).sum(-1).argmin(-1)


def _stretch(cells, size):
    """Read a grid at every pixel of a picture, whatever the two sizes are."""
    rows, columns = (((np.arange(size) + 0.5) * side / size).astype(int) for side in cells.shape)
    return cells[np.ix_(rows, columns)]


def _overlap(left, top):
    """Return where a frame placed at left, top in ours overlaps ours: our slice, then theirs."""
    rows = slice(max(0, top), FRAME + min(0, top)), slice(max(0, -top), FRAME + min(0, -top))
    columns = slice(max(0, left), FRAME + min(0, left)), slice(max(0, -left), FRAME + min(0, -left))
    return (rows[0], columns[0]), (rows[1], columns[1])


def _ramp(distance):
    """0 at a frame's edge, rising smoothly to 1 a border's width inside it."""
    t = np.clip(distance / BORDER, 0, 1)
    return t * t * (3 - 2 * t)


def _cover(offset, coords):
    """How much a neighbour's frame, offset tiles away along one axis, counts at these coordinates of ours."""
    if offset == 0:
        return np.ones(len(coords))
    start = offset * 512
    inside = np.minimum(coords - start, start + FRAME - coords)
    return np.where(inside > 0, _ramp(inside), 0.0)


def _mix(base, finished, coords):
    """Lay finished neighbours over part of a frame, each fading out across its border.

    `coords` are the frame's pixel positions that `base` covers. Return the mixture and how
    much of each pixel came from neighbours. At a neighbour's edge only the neighbour counts.
    """
    own = np.ones(base.shape[:2])
    total = np.zeros_like(base)
    for (dx, dy), theirs in finished.items():
        weight = _cover(dy, coords)[:, None] * _cover(dx, coords)[None, :]
        placed = np.zeros((FRAME, FRAME, 3))
        ours, mine = _overlap(dx * 512, dy * 512)
        placed[ours] = theirs[mine]
        part = np.ix_(coords.astype(int), coords.astype(int))
        total += weight[..., None] * placed[part]
        own *= 1 - weight
    weights = sum((_cover(dy, coords)[:, None] * _cover(dx, coords)[None, :] for dx, dy in finished), np.zeros(base.shape[:2]))
    mixed = (total + own[..., None] * base) / (weights + own)[..., None]
    return mixed, weights / (weights + own)


def _blend(frame, finished):
    """Cut a tile out of its frame, fading at each edge into the finished neighbour there."""
    return _mix(frame[BORDER:-BORDER, BORDER:-BORDER], finished, np.arange(BORDER, BORDER + 512) + 0.5)[0]


def _crop_with_sea(image, box, size):
    """Crop a box that may reach past the picture's edge, where there is only sea."""
    width, height = image.size
    padded = Image.new("RGB", (width * 3, height * 3), SEA_COLOUR)
    padded.paste(image, (width, height))
    west, north, east, south = box
    pixels = ((west + 1) * width, (north + 1) * height, (east + 1) * width, (south + 1) * height)
    return padded.resize((size, size), Image.Resampling.BICUBIC, box=pixels)


def _where(x, y):
    down = "north" if y < 0.42 else "south" if y > 0.58 else ""
    across = "west" if x < 0.42 else "east" if x > 0.58 else ""
    return "-".join(part for part in (down, across) if part) or "centre"


def _read(path):
    return json.loads(path.read_text("utf-8"))
