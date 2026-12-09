"""Read the documents a world is made from."""

import json
from pathlib import Path


def load(path):
    """Return the documents in a JSONL file. Each needs a unique id, a title and text."""
    docs, seen = [], set()
    for number, line in enumerate(Path(path).read_text("utf-8").splitlines(), 1):
        if not line.strip():
            continue
        doc = json.loads(line)
        for field in ("id", "title", "text"):
            if not isinstance(doc.get(field), str) or not doc[field].strip():
                raise ValueError(f"{path}:{number}: missing {field!r}")
        if doc["id"] in seen:
            raise ValueError(f"{path}:{number}: duplicate id {doc['id']!r}")
        seen.add(doc["id"])
        docs.append(doc)
    if len(docs) < 10:
        raise ValueError(f"{path}: a world needs at least 10 documents, found {len(docs)}")
    return docs
