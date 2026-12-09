"""Copy painted worlds and the viewer into a folder that any static web host can serve."""

import json
import shutil
from pathlib import Path

from .serve import VIEWER, worlds

FILES = ("world.json", "legend.json", "places.json", "documents.json", "maps/terrain.png")


def export(folders, out, depth=None):
    """Write a static copy of these worlds to out, in this order, keeping tiles down to depth.

    Returns the worlds kept, their tile count and the site's size in bytes.
    """
    out = Path(out)
    if out.exists() and any(out.iterdir()):
        raise ValueError(f"{out} is not empty; export into a new folder")
    folders = [Path(folder) for folder in folders]
    for folder in folders:
        if not (folder / "world.json").exists():
            raise ValueError(f"{folder} is not a surveyed world")
    if len({folder.name for folder in folders}) < len(folders):
        raise ValueError("two worlds share a folder name")
    out.mkdir(parents=True, exist_ok=True)
    for file in VIEWER.iterdir():
        if file.is_file():
            shutil.copy2(file, out / file.name)
    (out / ".nojekyll").touch()  # GitHub Pages: serve the files as they are

    kept, tiles = [], 0
    for folder in folders:
        index = _read(folder / "tiles" / "index.json")
        index = {key: tag for key, tag in index.items() if depth is None or int(key.split("/")[0]) <= depth}
        if not index:
            continue  # not painted, so nothing to see
        target = out / "worlds" / folder.name
        for name in FILES:
            (target / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(folder / name, target / name)
        (target / "settlements.json").write_text(json.dumps(_read(folder / "settlements.json")))
        for key in index:
            tile = f"tiles/{key}.webp"
            (target / tile).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(folder / tile, target / tile)
        (target / "tiles" / "index.json").write_text(json.dumps(index, sort_keys=True))
        kept.append(folder.name)
        tiles += len(index)
    if not kept:
        raise ValueError("none of these worlds has been painted yet")
    listed = {entry["name"]: entry for entry in worlds(out / "worlds")}
    (out / "worlds.json").write_text(json.dumps([listed[name] for name in kept]))  # the first one opens
    size = sum(file.stat().st_size for file in out.rglob("*") if file.is_file())
    return kept, tiles, size


def _read(path):
    return json.loads(path.read_text()) if path.exists() else {}
