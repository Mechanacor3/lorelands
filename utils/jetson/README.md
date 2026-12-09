# Image generation on a Jetson

This tool paints one square picture, 512×512 unless asked, with FLUX.2 klein 4B, fully offline, in a Docker container. Lorelands uses it as its image command. It is only for Jetson Orin boards. On other machines, use any command that accepts the options below.

Tested on an 8 GB Orin Nano with JetPack 6 (L4T R36.4.7), Docker and the NVIDIA container runtime.

## Set up

From the repository root:

```sh
utils/jetson/fetch-models
docker build -t lorelands/jetson-imagegen:flux2-klein-4b utils/jetson
export LORELANDS_IMAGEGEN="$PWD/utils/jetson/imagegen"
```

The first command downloads about 5 GB and checks each file. The build compiles [stable-diffusion.cpp](https://github.com/leejet/stable-diffusion.cpp) for the Orin GPU.

Keep the weights on an SSD. The same picture took 1 minute from an NVMe drive and nearly 4 from the built-in storage, because the weights are read from disk throughout the render. To keep them somewhere else, set `IMAGEGEN_MODELS` to that folder for both `fetch-models` and `imagegen`.

## Use it directly

```sh
utils/jetson/imagegen generate --out harbor.png 'A small harbor in watercolor'
utils/jetson/imagegen generate --out painted.png --ref map.png 'Repaint this map as a fantasy atlas'
```

| Option | What it does |
|---|---|
| `--out FILE` | Where to save the PNG. The log goes to `FILE.log`. Required. |
| `--ref FILE` | Show the model a reference image. Repeat for more. |
| `--init FILE` | Start from this image and repaint it. `--strength` (0 to 1) sets how much. |
| `--mask FILE` | With `--init`, repaint only the white areas. |
| `--size N` | Paint N×N, a multiple of 64 from 256 to 768. Lorelands asks for 640. |
| `--seed N` | Choose the seed. The default is 42. |

Expect 50 to 60 seconds from a prompt alone and 60 to 75 with one reference, and 80 to 95 at 640×640. For keeping a layout, `--ref` works far better than `--init` or `--mask`. The [bake-off](../../docs/bakeoff.md) shows why.

## Name regions and places

`utils/jetson/text-server` runs Qwen3-4B, which the image tool already downloaded, as a chat server on this machine only. Start it in a second terminal before a survey:

```sh
export LORELANDS_CHAT_URL=http://127.0.0.1:8092
```

It runs on the processor and takes about 5 minutes per world. Stop it before painting, because the two do not fit in 8 GB together.

## If it runs out of memory

A Jetson's GPU shares RAM with everything else, and files Linux has cached can crowd it out. The tool clears that cache before each render and limits it during the render. If a render still fails with `out of memory` in its log, close other programs. 768×768 did not fit on the 8 GB board.

Only one render runs at a time, and a second one stops with a message. Another tool can share the weights safely by locking `flux-2-klein-4b-Q4_0.gguf` with `flock`.

## Model licenses

The weights are downloaded, not included here. [FLUX.2 klein 4B](https://huggingface.co/black-forest-labs/FLUX.2-klein-4B), its VAE, [the GGUF conversion](https://huggingface.co/leejet/FLUX.2-klein-4B-GGUF) and [Qwen3-4B](https://huggingface.co/Qwen/Qwen3-4B-GGUF) were all listed as Apache-2.0 in December 2026.
