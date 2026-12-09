"""Name places and imagine their scenery with a local chat model. Optional.

Any OpenAI-compatible /v1/chat/completions server works. Without one, names are keywords
and scenery comes from the list in topics.py.
"""

import json
import os
import re
import urllib.request
from collections import Counter
from difflib import SequenceMatcher

URL = os.environ.get("LORELANDS_CHAT_URL", "")
MODEL = os.environ.get("LORELANDS_CHAT_MODEL", "default")
COLOURS = set(
    "red crimson scarlet orange terracotta ochre amber gold golden yellow green emerald teal blue azure indigo violet purple "
    "pink purple-pink lavender brown grey gray silver black white cream creamy ivory".split()
)


def name_regions(legend, titles):
    """Give each legend entry a name and scenery that suit its documents."""
    used = []
    for entry, group in zip(legend, titles):
        colour = entry["colour_name"]
        answer = _ask(
            "You are drawing a storybook fantasy atlas in which each region stands for a subject.\n"
            f"This region holds documents titled: {_list(group, 25)}.\n\n"
            'Suggest five very different "names" for it, each of two or three words. Each sounds like a land and fits all of the documents, not just one or two of them.\n\n'
            'Then pick three things a painter can draw on the land, seen from above, that suggest the subject:\n'
            f'- "land": a landform or plants, in {colour}\n'
            '- "buildings": one kind of building\n'
            '- "landmark": one large object or monument taken straight from the subject\n'
            "Use two to six plain words for each. Name solid, old-fashioned things only, never abstract or digital ones.\n"
            'For astronomy in indigo, good answers are "indigo crystal mountains", "domed stone observatories" and "giant brass telescopes". '
            'For chess in cream, "cream chequered meadows", "castle-shaped farmhouses" and "giant stone chess pieces".',
            {"land": 45, "buildings": 45, "landmark": 45},
        )
        entry["name"] = freshest(answer["names"], used)
        # The painter relies on each region keeping its own colour.
        land = " ".join(word for word in answer["land"].lower().split() if word not in COLOURS and word != colour)
        entry["scenery"] = f"{colour} {land}, {answer['buildings'].lower()} and {answer['landmark'].lower()}"
        used.append(entry["name"])


def name_places(titles, used=()):
    """Return one short place name per group of titles."""
    used = list(used)
    start = len(used)
    for group in titles:
        answer = _ask(
            "You are naming small places in a fantasy atlas in which each place stands for a topic.\n"
            f"This place holds documents titled: {_list(group, 12)}.\n"
            'Suggest five very different "names" for it, each of two or three words. Each makes the shared topic clear to a newcomer '
            "and sounds like a different kind of place, such as a wood, a market, a bridge, a mill or a hill.",
            {},
        )
        used.append(freshest(answer["names"], used))
    return used[start:]


def name_districts(titles, region, used=()):
    """Return a name and a landmark for each part of a settled region."""
    used = list(used)
    start, landmarks = len(used), []
    for group in titles:
        step = max(1, len(group) // 14)
        answer = _ask(
            f"You are drawing the districts of {region}, a region of a storybook fantasy atlas.\n"
            f"This district holds documents titled: {_list(group[::step], 14)}.\n"
            'Suggest five very different "names" for it, each of two or three words. Each makes what the documents share clear to a newcomer '
            "and sounds like a different kind of place, such as a wood, a market, a bridge, a mill or a hill.\n"
            'Also give one "landmark": a large solid object a painter could put there, seen from above, taken straight from the documents. '
            "Two to six plain words, nothing abstract or digital.",
            {"landmark": 45},
        )
        used.append(freshest(answer["names"], used))
        landmarks.append(answer["landmark"].lower())
    return used[start:], landmarks


def freshest(candidates, used):
    """Pick the candidate least like the names already on the map.

    Small models repeat themselves. Every earlier use of a word counts against a candidate,
    and so does looking like any one earlier name. Ties go to the model's first choice.
    """
    counts = Counter(word for name in used for word in _words(name))

    def staleness(name):
        likeness = max((SequenceMatcher(None, name.lower(), other.lower()).ratio() for other in used), default=0)
        return sum(counts[word] for word in _words(name)) + likeness

    return min(candidates, key=staleness)


def _words(name):
    return [word for word in re.findall(r"\w+", name.lower()) if word not in ("the", "of", "and", "s")]


def _list(titles, most):
    return "; ".join(titles[:most])


def _ask(prompt, fields):
    """Return five names and a short text for each extra field."""
    properties = {"names": {"type": "array", "items": {"type": "string", "minLength": 3, "maxLength": 30}, "minItems": 5, "maxItems": 5}}
    properties |= {field: {"type": "string", "minLength": 3, "maxLength": longest} for field, longest in fields.items()}
    schema = {"type": "object", "properties": properties, "required": list(properties), "additionalProperties": False}
    body = {
        "model": MODEL,
        "messages": [{"role": "user", "content": f"{prompt}\nAnswer in JSON."}],
        "temperature": 0.6,
        "seed": 1,
        "max_tokens": 300,
        "response_format": {"type": "json_schema", "json_schema": {"name": "answer", "schema": schema}},
        "chat_template_kwargs": {"enable_thinking": False},
    }
    request = urllib.request.Request(
        f"{URL}/v1/chat/completions", json.dumps(body).encode(), {"Content-Type": "application/json"}
    )
    with urllib.request.urlopen(request, timeout=600) as response:
        answer = json.loads(json.load(response)["choices"][0]["message"]["content"])
    tidy = {field: _tidy(answer[field], longest) for field, longest in fields.items()}
    return {"names": [" ".join(name.split()).strip(" .,") for name in answer["names"]], **tidy}


def _tidy(text, longest):
    """Keep the first thing named, without a last word cut off by the length limit."""
    first = re.split(r"[,;.]|[^\x00-\u024f]", text)[0]
    words = first.split()
    if len(first) >= longest and len(words) > 1:
        words.pop()
    return " ".join(words)
