# Lorelands

Lorelands turns a pile of documents into an illustrated world you can explore. Documents about similar things end up near each other, land rises where they gather, and each subject gets its own scenery. The aim is to zoom into a landscape of ideas and find a tiny geometry farm.

![Left: the surveyed map of 86 short documents. Right: the same map painted by a local image model.](docs/bakeoff/survey-and-painting.jpg)

*Left: a map computed from 86 short documents. Right: the same map painted by FLUX.2 on an 8 GB Jetson. Mathematics is the maze country in the west, space is the crystal mountains, history is the ruins in the east.*

Everything runs on your own machine. No text or images leave it.

**[Try the demo](https://mechanacor3.github.io/lorelands-demo/)**: five example worlds, painted on an 8 GB Jetson.

## How a world is made

| Phase | Command | What happens |
|---|---|---|
| 1. Survey | `lorelands survey` | Documents become a map, a legend and named places. No artwork. |
| 2. Paint | `lorelands paint` | An image model paints the whole world, then closer and closer tiles. |
| 3. Explore | `lorelands serve` | A browser map where you zoom, search and click through to the documents. `lorelands export` makes a copy for any static web host. |

## 1. Survey

You need [uv](https://docs.astral.sh/uv/) and a local embedding server with an OpenAI-style `/v1/embeddings` endpoint, such as `llama-server --embeddings` running `bge-small-en-v1.5`.

```sh
uv sync
uv run lorelands survey examples/little-library.jsonl worlds/little-library
```

Open `worlds/little-library/maps/labelled.png` to see every document as a dot on the finished map.

To use your own documents, write one JSON object per line. Each needs a unique `id`, a `title` and `text`. Add a `url` to link back to the source. [More example worlds](examples/README.md) show monsters, food, computing and music.

```json
{"id": "hyperbolic-geometry", "title": "Hyperbolic geometry", "text": "In hyperbolic geometry, many lines through a point..."}
```

The survey works in four steps:

1. Each document becomes a vector, and UMAP lays the vectors out in two dimensions. Only the first 300 words count.
2. Land rises where documents are dense. At most 35% of the world is land.
3. Similar documents are grouped into regions, and regions are split into places.
4. Each region gets a colour, a name and scenery.

By default, names are keywords and scenery comes from a list of eight in `topics.py`. If `LORELANDS_CHAT_URL` names a chat server, the model there invents both. A 4B model is enough for names like "Cheese Gorge", but it repeats itself, so it suggests five and Lorelands keeps the one least like those already on the map.

**Before painting, read `legend.json`.** The `scenery` line is what the painter will be told to draw, so change anything vague to something solid.

Distances on the map are suggestive, not measurements. Tiny changes to the input can rearrange the whole continent, so a finished world is never recalculated. `survey` refuses to write over one.

## 2. Paint

```sh
uv run lorelands paint worlds/little-library --dry-run
uv run lorelands paint worlds/little-library
uv run lorelands paint worlds/little-library --depth 6 --to "Hyperbolic geometry"
```

The first command only counts the paintings needed. The second paints down to level 2, where the world is 2048 pixels wide. Each further level has up to four times as many tiles, so the third follows a single path down to one document. Finished tiles are kept, and a stopped run carries on where it left off.

There are two ways to connect an image model.

**A server with OpenAI-style image endpoints**, such as [vLLM-Omni](https://docs.vllm.ai/projects/vllm-omni/):

```sh
export LORELANDS_IMAGE_URL=http://localhost:8000
```

Tiles go to `/v1/images/edits` with the reference picture attached, so the model must support image editing. Lorelands asks for 640×640, a tile and its border, and scales whatever comes back to that.

**A command.** On a Jetson Orin, [utils/jetson](utils/jetson/README.md) has one ready to use. Any other works if it can be called as below and writes a square PNG of the size asked, 512 if not given.

```sh
export LORELANDS_IMAGEGEN="$PWD/utils/jetson/imagegen"
# imagegen generate --seed N --out FILE --ref FILE [--size N] PROMPT
```

The prompts come from a [bake-off](docs/bakeoff.md) of ways to make a small model follow a map.

The whole world is painted one region at a time and then assembled by the map, which takes one picture per region plus one for the sea. Every closer tile is painted from the enlarged quarter of the tile above it, with a border that overlaps its neighbours so that the joins cannot be seen.

## Large collections

One big subject can crowd out the rest. Survey a balanced sample first, then **settle** the big collection inside one region. Nothing already on the map moves.

```sh
uv run lorelands settle worlds/machine-room Arcadia worlds/corpora/arcadia.jsonl
uv run lorelands paint worlds/machine-room --depth 6 --crowd 40
```

`--crowd 40` looks closer only at tiles that hold more than 40 documents, so the painting cost follows the documents instead of the zoom level. [From a hundred documents to a million](docs/scale.md) covers the limits.

## 3. Explore

```sh
uv run lorelands serve
```

Open <http://localhost:8600>. Tiles that are not painted yet are filled in from coarser ones, and new ones appear while you watch. Browsers keep finished tiles, so going back to a place is instant.

To let other computers on your network in, add `--host ::`. There is no password, and anyone who can reach the port can read every document in the folder.

To put worlds on the web, export them to a folder that any static host can serve, such as GitHub Pages:

```sh
uv run lorelands export worlds/kitchen worlds/bestiary --out site --depth 4
```

The first world opens the site. `--depth` leaves out finer tiles to keep the site small; the map fills in from coarser ones where tiles are missing. Only the viewer, the maps and the documents' titles, text and links are copied, so check that you may publish the documents' text.

`utils/publish-demo` does this and pushes the result to a Pages repository as a single commit, which is how [the demo](https://mechanacor3.github.io/lorelands-demo/) is published (its README is `examples/demo-README.md`).

## Settings

| Variable | Default | Meaning |
|---|---|---|
| `LORELANDS_EMBED_URL` | `http://127.0.0.1:8091` | Embedding server |
| `LORELANDS_EMBED_MODEL` | `bge-small-en-v1.5` | Model name sent to it |
| `LORELANDS_CHAT_URL` | none | Chat server for names and scenery |
| `LORELANDS_CHAT_MODEL` | `default` | Model name sent to it |
| `LORELANDS_IMAGE_URL` | none | Image server. If set, it is used instead of the command. |
| `LORELANDS_IMAGE_MODEL` | server's own | Model name sent to it |
| `LORELANDS_IMAGE_KEY` | none | Sent as a bearer token |
| `LORELANDS_IMAGE_SIZE` | `512x512` | Size to ask the server for in place of 512×512; other sizes in proportion. Must be square. |
| `LORELANDS_IMAGE_OPTIONS` | `{}` | Extra request fields as JSON, such as `{"num_inference_steps": 4}` |
| `LORELANDS_IMAGEGEN` | `imagegen` | Image command |

## Development

```sh
uv run pytest
```

The tests need no GPU and no servers.

## License

[Apache-2.0](LICENSE). Models are downloaded separately and have their own licenses. The viewer includes [Leaflet](https://leafletjs.com), which is under the [BSD 2-Clause license](src/lorelands/viewer/leaflet.LICENSE).
