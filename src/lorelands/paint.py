"""Ask a local image generator for one 512 x 512 painting."""

import hashlib
import json
import os
import subprocess
import time
from pathlib import Path

from PIL import Image

from .maps import TILE

COMMAND = os.environ.get("LORELANDS_IMAGEGEN", "imagegen")


def paint(out, prompt, refs=(), init=None, strength=None, mask=None, seed=1):
    """Paint to `out`, save a record beside it, and return the seconds taken.

    A painting whose record matches the request is reused, and 0 is returned.
    """
    out = Path(out)
    record = out.with_suffix(".json")
    request = {
        "prompt": prompt,
        "refs": [_stamp(ref) for ref in refs],
        "init": init and _stamp(init),
        "strength": strength,
        "mask": mask and _stamp(mask),
        "seed": seed,
    }
    if out.exists() and record.exists() and json.loads(record.read_text())["request"] == request:
        return 0.0

    command = [COMMAND, "generate", "--seed", str(seed), "--out", str(out.resolve())]
    for ref in refs:
        command += ["--ref", str(ref)]
    for flag, value in (("--init", init), ("--strength", strength), ("--mask", mask)):
        if value is not None:
            command += [flag, str(value)]
    out.parent.mkdir(parents=True, exist_ok=True)
    record.unlink(missing_ok=True)
    out.unlink(missing_ok=True)
    started = time.monotonic()
    result = subprocess.run([*command, prompt], capture_output=True, text=True, timeout=900)
    seconds = round(time.monotonic() - started, 1)
    if result.returncode:
        raise RuntimeError(f"painting {out} failed after {seconds}s: {result.stderr.strip()} (see {out}.log)")
    with Image.open(out) as image:
        if image.size != (TILE, TILE):
            raise RuntimeError(f"{out} is {image.size}, expected {TILE} x {TILE}")
    record.write_text(json.dumps({"request": request, "seconds": seconds}, indent=2) + "\n")
    return seconds


def _stamp(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()[:16]
