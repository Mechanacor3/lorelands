"""Ask an image model for one square painting, 512 x 512 unless asked.

There are two kinds of painter. LORELANDS_IMAGE_URL names a server with OpenAI-style image
endpoints, such as vLLM-Omni. Otherwise LORELANDS_IMAGEGEN names a command to run.
"""

import base64
import hashlib
import io
import json
import os
import subprocess
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path

from PIL import Image

from .maps import TILE

COMMAND = os.environ.get("LORELANDS_IMAGEGEN", "imagegen")
URL = os.environ.get("LORELANDS_IMAGE_URL", "").rstrip("/").removesuffix("/v1")
MODEL = os.environ.get("LORELANDS_IMAGE_MODEL", "")
KEY = os.environ.get("LORELANDS_IMAGE_KEY", "")
SIZE = os.environ.get("LORELANDS_IMAGE_SIZE", f"{TILE}x{TILE}")  # for a 512 painting; others in proportion
OPTIONS = json.loads(os.environ.get("LORELANDS_IMAGE_OPTIONS", "{}"))


def paint(out, prompt, refs=(), init=None, strength=None, mask=None, seed=1, size=TILE):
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
    if size != TILE:
        request["size"] = size
    if out.exists() and record.exists() and json.loads(record.read_text())["request"] == request:
        return 0.0

    out.parent.mkdir(parents=True, exist_ok=True)
    record.unlink(missing_ok=True)
    out.unlink(missing_ok=True)
    started = time.monotonic()
    if URL:
        if init or mask:
            raise ValueError("the image server takes reference images only, not --init or --mask")
        _ask_server(out, prompt, refs, seed, size)
    else:
        _run_command(out, prompt, refs, init, strength, mask, seed, size)
    seconds = round(time.monotonic() - started, 1)
    painter = {"url_model": MODEL or "server default", "size": SIZE, **OPTIONS} if URL else {"command": Path(COMMAND).name}
    record.write_text(json.dumps({"request": request, "painter": painter, "seconds": seconds}, indent=2) + "\n")
    return seconds


def _run_command(out, prompt, refs, init, strength, mask, seed, size):
    command = [COMMAND, "generate", "--seed", str(seed), "--out", str(out.resolve())]
    if size != TILE:
        command += ["--size", str(size)]
    for ref in refs:
        command += ["--ref", str(ref)]
    for flag, value in (("--init", init), ("--strength", strength), ("--mask", mask)):
        if value is not None:
            command += [flag, str(value)]
    result = subprocess.run([*command, prompt], capture_output=True, text=True, timeout=900)
    if result.returncode:
        raise RuntimeError(f"painting {out} failed: {result.stderr.strip()} (see {out}.log)")
    with Image.open(out) as image:
        if image.size != (size, size):
            raise RuntimeError(f"{out} is {image.size}, expected {size} x {size}")


def _ask_server(out, prompt, refs, seed, size):
    """Use /v1/images/edits when there are reference images and /v1/images/generations when not."""
    side = round(int(SIZE.split("x")[0]) * size / TILE / 16) * 16
    fields = {"prompt": prompt, "n": 1, "size": f"{side}x{side}", "seed": seed, "response_format": "b64_json", **OPTIONS}
    if MODEL:
        fields["model"] = MODEL
    if refs:
        endpoint = "edits"
        body, content_type = _multipart(fields, [Path(ref) for ref in refs])
    else:
        endpoint = "generations"
        body, content_type = json.dumps(fields).encode(), "application/json"
    headers = {"Content-Type": content_type}
    if KEY:
        headers["Authorization"] = f"Bearer {KEY}"
    request = urllib.request.Request(f"{URL}/v1/images/{endpoint}", body, headers)
    try:
        with urllib.request.urlopen(request, timeout=900) as response:
            picture = base64.b64decode(json.load(response)["data"][0]["b64_json"])
    except urllib.error.HTTPError as error:
        raise RuntimeError(f"painting {out} failed: HTTP {error.code} {error.read(500).decode(errors='replace')}") from error
    except urllib.error.URLError as error:
        raise RuntimeError(f"painting {out} failed: {error.reason}") from error
    image = Image.open(io.BytesIO(picture)).convert("RGB")
    if image.width != image.height:
        raise RuntimeError(f"the image server returned {image.size}, expected a square")
    if image.width != size:  # a server may paint larger for a crisper tile
        image = image.resize((size, size), Image.Resampling.LANCZOS)
    image.save(out)


def _multipart(fields, images):
    boundary = uuid.uuid4().hex
    body = io.BytesIO()
    for name, value in fields.items():
        body.write(f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n'.encode())
    for i, image in enumerate(images):
        body.write(
            f'--{boundary}\r\nContent-Disposition: form-data; name="image"; filename="reference{i}.png"\r\n'
            "Content-Type: image/png\r\n\r\n".encode()
        )
        body.write(image.read_bytes() + b"\r\n")
    body.write(f"--{boundary}--\r\n".encode())
    return body.getvalue(), f"multipart/form-data; boundary={boundary}"


def _stamp(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()[:16]
