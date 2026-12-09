# Bake-off: how to make an image model follow a map

December 2026. FLUX.2 klein 4B (Q4, four steps) on an 8 GB Jetson Orin Nano, 512×512, through stable-diffusion.cpp.

A Lorelands world starts as a computed map. The question was how to get a small local model to paint that map without moving the coast or swapping the regions, and then to paint closer views that still fit together.

## Answer

1. **Whole world:** paint the sea and each region on its own, each from a close-up of the map in which all the land is that region's colour. Then lay the pieces out by the map. Asked for eight kinds of scenery in one picture, a small model puts some in the wrong place.
2. **First step closer:** give it the enlarged quarter of the parent painting as one reference, and ask only for a sharper version.
3. **Further in:** use the parent the same way, but also ask for small new things that suit the scale, such as farms and then courtyards. Where there is sea, say firmly that it stays empty.
4. **Colour:** take each tile's broad colours from its parent afterwards, with ordinary image processing.
5. **Neighbours:** paint every closer tile with a border that overlaps its neighbours, show the finished neighbours in the reference, and fade into them across the border.

`lorelands paint` does exactly this. Most setups below were painted once, with one seed and one world, and judged by eye. Treat the results as strong hints rather than measurements.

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

## Round 6: five levels down

![Four wordings, each followed down five levels](bakeoff/descent.jpg)

Each row follows one point in the mathematics region, and each tile is painted from the one before it.

- **Sharpen** stays faithful, but nothing new appears. By level 4 the view is one enormous windmill.
- **Enrich** asks for new details that suit the scale. Cottages appear at level 2, and by level 5 there is a farmhouse beside a geometric hedge garden, with a well and tiny people. It also planted forests in the sea at level 1.
- **Reveal** asks for a view from lower down. It makes the best farm, at level 4, but moves things, so neighbouring tiles would not join.
- **Coastal** is enrich with the sea protected. The water stays empty, and by level 5 there is a farmstead by a pond. At level 1 its general wording ("mountain ranges and large towns") replaced the mazes with mountains, which is why the first step closer only sharpens.

## Round 7: the whole world in one picture, three ways, three seeds

![Nine paintings of the kitchen world](bakeoff/whole-prompts.jpg)

With five Wikipedia worlds to paint, the method of round 2 kept losing or swapping regions. On the kitchen world, three wordings were tried with three seeds each: scenery named by position, by colour, or only a few named things placed on the existing colours.

"Land" is the share of land whose painted colour is closest to its planned colour, and "sea" the same for the sea. The map itself scores 81% land, because hills and shading move colours too. The nine paintings scored 8% to 44%. Every one is lovely, and every one has wheat where the cheese should be, or something like it. Naming fewer things was worst.

## Round 8: one region at a time

![The map, the best single painting, and the assembled painting](bakeoff/whole.jpg)

Each region was painted from a close-up of its own part of the map, with all the land in that region's colour, so the model had only one kind of scenery to think about. The sea was painted once, from the whole map. The pieces were laid out by the map, with soft edges.

Every landmark lands in its own region, and each region gets about three times the detail, because the close-up fills the picture. Land scored 58%, against 44% for the best single painting, and the sea 94%. The score is lower than the map's because each region now has mountains, fields and buildings of other colours in it.

Two things went wrong on the way:

- **The painter adds a coast that isn't there.** A region in the middle of the island came back as an island in a moat. Close-ups with no sea in them now say nothing about the sea and ask for land "to every edge". Each piece is also checked for water where the map has land, and painted again with another seed if more than 4% is water, up to three tries, keeping the driest. With the new wording the moat region came back dry first time. The grey region stayed near 8% water in all three tries, as a lake by its shore, which looks natural enough.
- **"Leave it blank" makes the sea blank too.** A first version showed only one region at a time, with the rest of the land pale and the instruction to leave it as empty paper. The sea turned to paper (22%).

This costs one picture per region and one for the sea, nine for a world of eight regions, about ten minutes. Below the whole world nothing changes.

## Round 9: overlapping borders

![The same corner painted one tile at a time, and with overlapping borders](bakeoff/overlap.jpg)

Painted one at a time, each tile is a separate guess. Fields stop at the join, and a house can be twice the size of the one across the line. Four guesses meet at every corner.

Now each tile is painted as a 640-pixel square, the 512-pixel tile with a 64-pixel border all round. In the reference, the border shows any neighbours already finished. Tiles are painted row by row, so the one completing a corner sees all three others. Each painting is kept with its border. The tile itself is cut out of the middle and, within 64 pixels of a finished neighbour, fades into that neighbour's border, so at the join itself it matches what is already shown.

Two details mattered. Pasting neighbours into the reference with a hard edge drew a line that the painter copied, so they fade into the enlarged parent across their borders. And seams pass down the levels: closer tiles painted under old seams copied them too. The comparison above repaints levels 1 to 3 the new way.

"Seam" is the average colour step across the joins, divided by the average step between neighbouring pixels elsewhere, so 1.0 means the joins cannot be found. One at a time scored 2.05 at level 2 and 1.98 at level 3. Overlapping borders scored 1.14 and 1.11. A tile takes about 85 seconds instead of 65.

Letting finished neighbours, rather than the parent, set the broad colours of the border made no measurable difference (1.16 either way) but is kept, because it cannot hurt.

## Cost

A tile took 60 to 85 seconds, and about 85 with overlapping borders. Tiles of open sea are enlarged from their parent and cost nothing.

## Still open

- **Large objects stay large.** A windmill painted on the world map is still a giant next to the cottages at level 4.
- **Colours drift towards yellow-green** over several levels.

## Run it again

```sh
uv run lorelands survey examples/little-library.jsonl worlds/bakeoff
for round in root prompts child closer seam; do
    uv run python experiments/bakeoff.py worlds/bakeoff $round
done
uv run python experiments/descent.py worlds/bakeoff 0.20 0.44
uv run python experiments/whole.py worlds/kitchen
uv run python experiments/pieces.py worlds/kitchen
uv run python experiments/seams.py worlds/kitchen 3 2 3
```

The first two lines are 36 renders, the next two 18, and the last 17. Round 8 itself is `lorelands paint --depth 0`. The world will differ from the one pictured, which was surveyed before the embedding step was made exactly repeatable.
