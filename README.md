# Lorelands

Lorelands turns a pile of documents into an illustrated world you can explore. Documents about similar things end up near each other, land rises where they gather, and each subject gets its own scenery. The aim is to zoom into a landscape of ideas and find a tiny geometry farm.

![Left: the surveyed map of 86 short documents. Right: the same map painted by a local image model.](docs/bakeoff/survey-and-painting.jpg)

*Left: a map computed from 86 short documents. Right: the same map painted by FLUX.2 on an 8 GB Jetson. Mathematics is the maze country in the west, space is the crystal mountains, history is the ruins in the east.*

Everything runs on your own machine. No text or images leave it.

## How a world is made

| Phase | What happens | Status |
|---|---|---|
| 1. **Survey** | Documents become a map, a legend and named places. No artwork. | Works |
| 2. **Paint** | An image model paints the whole world, then repaints it in finer tiles. | Method chosen in the [bake-off](docs/bakeoff.md); no command yet |
| 3. **Explore** | A browser map where you zoom, pan and click through to the documents. | Not started |

## Survey your first world

You need [uv](https://docs.astral.sh/uv/) and a local embedding server with an OpenAI-style `/v1/embeddings` endpoint, such as `llama-server --embeddings` running `bge-small-en-v1.5`.

```sh
uv sync
uv run lorelands survey examples/little-library.jsonl worlds/little-library
```

```text
pattern gardens          18 documents   theory, geometry, studies, euclid
observatory highlands    11 documents   sun, star, stars, antikythera
old ruins                16 documents   empire, mediterranean, silk, ancient
...
100% of documents are on land. Maps are in worlds/little-library/maps/
```

Open `maps/labelled.png` first. It shows every document as a dot on the finished map, with the places named.

To use your own documents, write one JSON object per line. Each needs a unique `id`, a `title` and `text`. Other fields are kept.

```json
{"id": "hyperbolic-geometry", "title": "Hyperbolic geometry", "text": "In hyperbolic geometry, many lines through a point..."}
```

Only the first 300 words of each document, counting its title, decide where it goes.

### What the survey decides

1. Each document becomes a vector, and UMAP lays the vectors out in two dimensions.
2. Land rises where documents are dense. At most 35% of the world is land.
3. Similar documents are grouped into regions, and regions are split into places. Names come from each group's most distinctive words.
4. Each region gets the scenery that best suits its subject, from a list of eight in `topics.py`.

Distances on the map are suggestive, not measurements. Tiny changes to the input can rearrange the whole continent, so a finished world is never recalculated. `survey` refuses to write over one.

## Settings

| Variable | Default | Meaning |
|---|---|---|
| `LORELANDS_EMBED_URL` | `http://127.0.0.1:8091` | Embedding server |
| `LORELANDS_EMBED_MODEL` | `bge-small-en-v1.5` | Model name sent to it |
| `LORELANDS_IMAGEGEN` | `imagegen` | Image command, used only by the bake-off so far |

On a Jetson Orin, [utils/jetson](utils/jetson/README.md) provides a ready-made image command. Any other works if it is called as `imagegen generate --seed N --out FILE [--ref FILE]... [--init FILE --strength X [--mask FILE]] PROMPT` and writes a 512×512 PNG.

## Development

```sh
uv run pytest
```

The tests need no GPU and no servers.

## License

[Apache-2.0](LICENSE). Models are downloaded separately and have their own licenses.
