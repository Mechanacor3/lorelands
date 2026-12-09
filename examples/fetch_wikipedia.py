"""Turn a list of Wikipedia titles into documents for Lorelands.

    python examples/fetch_wikipedia.py examples/bestiary.titles worlds/corpora/bestiary.jsonl

A line such as "Category:1985 video games" stands for every article in that category.
Each document is an article's introduction, with a link back to it. The text belongs to
Wikipedia's authors under CC BY-SA 4.0, so it is downloaded here rather than included.
"""

import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

API = "https://en.wikipedia.org/w/api.php"
LICENSE = "CC BY-SA 4.0"


def fetch(titles):
    """Return the articles with these titles, 20 at most."""
    return ask(
        redirects=1, prop="extracts|info", exintro=1, explaintext=1, exlimit="max", inprop="url", titles="|".join(titles)
    )["query"]["pages"]


def members(category):
    """Return the titles of the articles in a category, without its subcategories."""
    titles, more = [], {}
    while True:
        answer = ask(list="categorymembers", cmtitle=category, cmtype="page", cmnamespace=0, cmlimit=500, **more)
        titles += [page["title"] for page in answer["query"]["categorymembers"]]
        if "continue" not in answer:
            return titles
        more = answer["continue"]


def ask(**query):
    query = {"action": "query", "format": "json", "formatversion": 2, **query}
    request = urllib.request.Request(
        f"{API}?{urllib.parse.urlencode(query)}", headers={"User-Agent": "lorelands-example-fetcher/0.1"}
    )
    for attempt in range(6):
        try:
            with urllib.request.urlopen(request, timeout=60) as response:
                return json.load(response)
        except urllib.error.HTTPError as error:
            if error.code not in (429, 503) or attempt == 5:
                raise
            wait = error.headers.get("Retry-After", "")
            wait = max(int(wait) if wait.isdigit() else 0, 30 * 2**attempt)
            print(f"Wikipedia asked us to slow down; waiting {wait}s", file=sys.stderr, flush=True)
            time.sleep(wait)


def main(source, target):
    titles = []
    for line in Path(source).read_text("utf-8").splitlines():
        if line.startswith("Category:"):
            titles += members(line.strip())
        elif line.strip():
            titles.append(line.strip())
    titles = list(dict.fromkeys(titles))
    print(f"{len(titles)} titles", flush=True)
    docs = {}
    for start in range(0, len(titles), 20):
        for page in fetch(titles[start : start + 20]):
            text = " ".join(page.get("extract", "").split())
            if page.get("missing") or len(text.split()) < 20 or "may refer to:" in text:
                print(f"skipped {page['title']}", file=sys.stderr)
                continue
            docs[str(page["pageid"])] = {
                "id": str(page["pageid"]), "title": page["title"], "text": text,
                "url": page["canonicalurl"], "revision": page["lastrevid"], "license": LICENSE,
            }
        time.sleep(5)
    Path(target).parent.mkdir(parents=True, exist_ok=True)
    with open(target, "w", encoding="utf-8") as out:
        for doc in sorted(docs.values(), key=lambda doc: doc["title"]):
            out.write(json.dumps(doc, ensure_ascii=False) + "\n")
    print(f"{len(docs)} documents in {target}")


if __name__ == "__main__":
    main(*sys.argv[1:])
