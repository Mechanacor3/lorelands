# Bake-off: how to make an image model follow a map

December 2026. FLUX.2 klein 4B (Q4, four steps) on an 8 GB Jetson Orin Nano, 512×512, through stable-diffusion.cpp.

A Lorelands world starts as a computed map. The question was how to get a small local model to paint that map without moving the coast or swapping the regions, and then to paint closer views that still fit together.

## Answer

1. **Whole world:** give the model the map as one reference image, and say in the prompt where each kind of scenery goes.
2. **Closer tiles:** give it the enlarged quarter of the parent painting as one reference, and ask only for a sharper version. Do not describe the contents.
3. **Colour:** take each tile's broad colours from its parent afterwards, with ordinary image processing. This also hides most of the seam between neighbours.

Each setup was painted once, with one seed and one world, and judged by eye. Treat this as a strong hint rather than a measurement.

## Round 1: what to give the model

![Four paintings of the same map](bakeoff/root.jpg)

The red line is the planned coast. One reference held it best. Two references (height and regions separately) tilted the view. Starting from the map and repainting it drew a different island. Combining a reference with repainting looked the same as the reference alone.

All four put scenery in the wrong regions. Space, in the south-west, became a forest.

## Round 2: what to say

![Three prompts compared](bakeoff/prompts.jpg)

Naming the position of each kind of scenery ("south-west: indigo crystal highlands with domed observatories") put nearly all of it in the right place. One small grey region in the middle was lost. Asking only to keep the colours was the most faithful and the least interesting.

"Regions" is the share of land whose painted colour is closest to its planned colour. It is rough, and means little for the closer tiles below.

## Round 3: one level closer, describing the contents

![Four closer tiles with the coast in the wrong place](bakeoff/child.jpg)

Attractive and wrong. This tile is mostly sea, but the prompt listed its scenery, so the model made room for all of it.

## Round 4: one level closer, asking only for sharper detail

![Three closer tiles, the first matching the planned coast](bakeoff/closer.jpg)

With the enlarged parent as a reference ("sharpen"), the coast landed on the planned line and the mountains and trees stayed in place. The colours drifted. Repainting from the parent moved things even at low strength.

## Round 5: joining neighbours

![Two neighbouring tiles before and after colour matching and seam repair](bakeoff/seam.jpg)

As painted, the two tiles have clearly different colours. After matching each to its parent, the coast and trees run across the join, and only a faint line remains in the open sea. Repainting a masked strip over the seam made it far worse.

## Cost

Closer tiles took about 80 seconds each here, including a 10-second pause of the embedding server that later proved unnecessary. At about 70 seconds each, the 85 tiles of a full overview (1 + 4 + 16 + 64) would take about 1 hour 40 minutes.

## Still open

- **Does it hold for several levels?** Only one step closer was tested. Small errors may add up.
- **Where does new detail come from?** "Sharpen" keeps what is there. Going from a region down to a single farm needs new things to appear without moving the old ones.
- **Does it hold for other worlds and seeds?**

## Run it again

```sh
uv run lorelands survey examples/little-library.jsonl worlds/bakeoff
for round in root prompts child closer seam; do
    uv run python experiments/bakeoff.py worlds/bakeoff $round
done
```

That is 16 renders. The world will differ from the one pictured, which was surveyed before the embedding step was made exactly repeatable.
