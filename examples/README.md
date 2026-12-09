# Examples

| World | Documents | Source |
|---|---|---|
| `little-library` | 86 short notes on science, history, art and food | Included here, written for Lorelands |
| `bestiary` | 122 monsters, spirits and legends | Wikipedia |
| `kitchen` | 146 dishes, drinks and ingredients | Wikipedia |
| `machine-room` | 151 topics in computing | Wikipedia |
| `music-hall` | 153 instruments, composers and genres | Wikipedia |
| `arcadia` | 3,619 video games of the 1980s, settled into the machine room | Wikipedia categories |

The Wikipedia worlds are lists of article titles. Fetch the articles' introductions, then use them like any other documents:

```sh
python examples/fetch_wikipedia.py examples/bestiary.titles worlds/corpora/bestiary.jsonl
uv run lorelands survey worlds/corpora/bestiary.jsonl worlds/bestiary --regions 8
uv run lorelands paint worlds/bestiary
```

Wikipedia's text is under [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/), which is why it is downloaded rather than included. Each document keeps a link to its article, and the map shows it. Articles change, so your map will differ from the pictures.

Arcadia is too big to survey next to 150 other documents, so it is settled into the machine room's game region instead:

```sh
python examples/fetch_wikipedia.py examples/arcadia.titles worlds/corpora/arcadia.jsonl
uv run lorelands settle worlds/machine-room Arcadia worlds/corpora/arcadia.jsonl
```

To make your own world from Wikipedia, write a file with one title per line. A line such as `Category:1984 video games` brings in every article in that category.
