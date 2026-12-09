"""Draw the world's plain maps and cut tiles out of them."""

import numpy as np
from PIL import Image, ImageDraw
from scipy.ndimage import gaussian_filter

TILE = 512


def bounds(depth, x, y):
    """Return the world box (west, north, east, south) of a tile."""
    side = 2**depth
    if not (0 <= x < side and 0 <= y < side):
        raise ValueError(f"no tile {depth}/{x}/{y}")
    return x / side, y / side, (x + 1) / side, (y + 1) / side


def crop(image, box, size=TILE):
    """Cut a world box out of a world-wide image and scale it to a tile."""
    width, height = image.size
    west, north, east, south = box
    pixels = (west * width, north * height, east * width, south * height)
    return image.resize((size, size), Image.Resampling.BICUBIC, box=pixels)


def parent_quadrant(parent, x, y):
    """Enlarge the quarter of a parent tile that child x, y covers."""
    left, top = x % 2 / 2, y % 2 / 2
    return crop(parent, (left, top, left + 0.5, top + 0.5))


def match_colour(image, parent, hue_reach=24, light_reach=48, trust=None):
    """Keep a painting's detail but take its broad colours and brightness from its parent.

    `trust` weighs the parent's pixels, so that some parts of it, such as finished
    neighbours, count for more than others.
    """
    new, old = (np.asarray(i.convert("YCbCr"), float) for i in (image, parent))
    trust = np.ones(new.shape[:2]) if trust is None else np.asarray(trust, float)
    matched = new.copy()
    for channel, reach in enumerate((light_reach, hue_reach, hue_reach)):
        spread = gaussian_filter(trust, reach, mode="nearest")
        matched[..., channel] += gaussian_filter(trust * (old[..., channel] - new[..., channel]), reach, mode="nearest") / spread
    return Image.fromarray(np.clip(matched, 0, 255).astype(np.uint8), "YCbCr").convert("RGB")


def terrain(elevation, weights, colours):
    """Colour the land by region and height, and the sea by depth."""
    land = np.tensordot(weights, np.asarray(colours, np.float32), axes=(0, 0))
    south, east = np.gradient(elevation)
    light = np.clip(1 - 18 * (south + east), 0.75, 1.25) * (0.88 + 0.3 * np.clip(elevation, 0, 1))
    depth = np.clip(-elevation, 0, 1)[..., None] ** 0.7
    sea = np.array([126, 190, 200]) * (1 - depth) + np.array([40, 92, 138]) * depth
    return _image(np.where(elevation[..., None] > 0, land * light[..., None], sea))


def relief(elevation):
    """Grey land that brightens with height, on a flat blue sea."""
    grey = (90 + 165 * np.clip(elevation, 0, 1) ** 0.6)[..., None].repeat(3, -1)
    return _image(np.where(elevation[..., None] > 0, grey, np.array([30, 80, 160])))


def regions(elevation, weights, colours):
    """Flat region colours on land, with plain blue sea."""
    flat = np.asarray(colours, np.float32)[weights.argmax(0)]
    return _image(np.where(elevation[..., None] > 0, flat, np.array([30, 80, 160])))


def labelled(image, xy, places, place_names):
    """Mark each document and name each place, for people rather than the painter."""
    image = image.resize((1536, 1536), Image.Resampling.LANCZOS)
    draw = ImageDraw.Draw(image)
    for x, y in xy * image.width:
        draw.ellipse((x - 4, y - 4, x + 4, y + 4), fill="white", outline="black")
    for label, name in enumerate(place_names):
        x, y = np.median(xy[places == label], axis=0) * image.width
        draw.text((x, y + 8), name, "white", anchor="ma", font_size=20, stroke_width=3, stroke_fill="black")
    return image


def _image(array):
    return Image.fromarray(np.clip(array, 0, 255).astype(np.uint8))
