"""Turn text into vectors with a local OpenAI-compatible embedding server."""

import hashlib
import json
import os
import urllib.request
from pathlib import Path

import numpy as np

URL = os.environ.get("LORELANDS_EMBED_URL", "http://127.0.0.1:8091")
MODEL = os.environ.get("LORELANDS_EMBED_MODEL", "bge-small-en-v1.5")
MAX_WORDS = 300  # keeps ordinary English under the model's 512-token limit


def embed(texts, cache_dir):
    """Return one unit-length vector per text, reusing any already in the cache."""
    cache_dir = Path(cache_dir)
    cache_dir.mkdir(parents=True, exist_ok=True)
    texts = [" ".join(text.split()[:MAX_WORDS]) for text in texts]
    files = [
        cache_dir / (hashlib.sha256(f"{MODEL}\0{text}".encode()).hexdigest() + ".npy")
        for text in texts
    ]
    todo = [i for i, file in enumerate(files) if not file.exists()]
    for i in todo:
        # One at a time: batching shifts the numbers slightly, which would move the map.
        np.save(files[i], _request(texts[i]))
    return np.stack([np.load(file) for file in files])


def _request(text):
    request = urllib.request.Request(
        f"{URL}/v1/embeddings",
        json.dumps({"model": MODEL, "input": text}).encode(),
        {"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=120) as response:
        vector = np.array(json.load(response)["data"][0]["embedding"], np.float32)
    if not np.isfinite(vector).all() or not vector.any():
        raise RuntimeError("the embedding server returned an invalid vector")
    return vector / np.linalg.norm(vector)
