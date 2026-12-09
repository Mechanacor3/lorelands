# From a hundred documents to a million

Zoom levels are the easy part. Each one holds four times as much, so they grow slowly while everything else grows quickly. These figures allow about four documents for each of the closest tiles, with a third of the world as land:

| Documents | Zoom levels | Tiles to paint | At 70 s a tile | At 3 s a tile |
|---|---|---|---|---|
| 150 | 4 | 50 | 1 hour | 3 minutes |
| 4,000 | 6 | 1,300 | 1 day | 1 hour |
| 10,000 | 7 | 3,300 | 3 days | 3 hours |
| 100,000 | 9 | 33,000 | 4 weeks | 1 day |
| 1,000,000 | 10 | 330,000 | 9 months | 12 days |

70 seconds is what an 8 GB Jetson takes. 3 seconds is a guess at a large GPU, not a measurement.

## What breaks, and what to do

**One subject crowds out the rest.** Suppose a world of computing has 100 documents on BASIC and 4,000 on the games of the 1980s. Surveyed together, games become the continent and BASIC a village on its edge. So draw the continent from a balanced sample, then **settle** the large collection inside its region:

```sh
uv run lorelands settle worlds/machine-room Arcadia worlds/corpora/arcadia.jsonl
```

The newcomers are laid out by similarity, and that layout is poured into the region's shape. The coast, the paintings and the documents already there do not move. The region gets its own districts, each with a name and, if a chat model is connected, a landmark for the painter.

**Most deep tiles have nothing in them.** Painting another level everywhere costs four times as much, mostly for empty fields. So look closer only where it is crowded:

```sh
uv run lorelands paint worlds/machine-room --depth 7 --crowd 10
```

A tile is split only if it holds more than 10 documents. The cost then follows the number of documents, as in the table, instead of the zoom level.

**Comparing every pair runs out of memory.** The tree behind regions and places would need 0.4 GB for 10,000 documents and 4 TB for a million. Above 5,000, Lorelands first gathers documents into 2,500 small crowds and builds the tree from those. Pouring a layout into a region took 38 seconds for a million made-up points.

## What works today

- **Up to about 10,000 documents** should work, in one survey or settled into regions. The largest real test so far settled 3,610 games of the 1980s into one region of a 151-document world, in two minutes on the Jetson, most of it embedding.
- **At 100,000**, the viewer needs work. It downloads every document at the start, so documents would have to load tile by tile, as pictures do.
- **At a million**, two more things change. UMAP needs a machine with much more memory, or a layout learned from a sample. And nobody paints 330,000 tiles in advance: the top levels are painted first, and the rest when somebody goes there. Every tile depends only on its parent, so that fits the design, but the map server cannot ask for paintings yet.

Settling could also repeat itself. Arcadia could have a district for text adventures with 10,000 fan-made ones inside it. For now a region can be settled once.
