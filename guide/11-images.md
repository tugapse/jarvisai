# 11. Images

The Brain Server can draw images on its GPU, next to the chat models: `ai image` for plain images,
`ai sprite` for pixel-art game sprites, and an OpenAI-style HTTP API for everything else. The
engine is [stable-diffusion.cpp](https://github.com/leejet/stable-diffusion.cpp) (through
stable-diffusion-cpp-python), with GGUF models small enough for an 8 GB GPU.

> This page grows with the feature. Last update: v3.37.0 (December 2026), the first release with
> images. See [Status and roadmap](#status-and-roadmap) for what works, what doesn't yet and what's next.

- [Quick start](#quick-start)
- [Installing](#installing)
- [How it works](#how-it-works)
- [ai image](#ai-image)
- [ai sprite](#ai-sprite)
- [HTTP API](#http-api)
- [Image model configs](#image-model-configs)
- [Performance](#performance)
- [Troubleshooting](#troubleshooting)
- [Status and roadmap](#status-and-roadmap)
- [Code map](#code-map)

---

## Quick start

On the machine with the GPU (the Brain Server):

```bash
ai install                    # choose "Image generation (stable-diffusion.cpp)"
ai service restart            # or restart `ai server` however you run it
```

From any machine that uses it (directly, or through a relay):

```bash
ai image "a red fox in the snow"
ai sprite "a young warrior with a sword" --table --mirror
```

The first request downloads the model files from Hugging Face (several GB, once) and loads them.

## Installing

`ai install` → **Image generation (stable-diffusion.cpp)**. There are no prebuilt CUDA packages for
Linux, so the installer builds it:

- **NVIDIA GPU + CUDA toolkit (`nvcc`)**: it downloads the stable-diffusion-cpp-python source from
  PyPI, patches the bundled ggml for CUDA 13.x toolkits (the fix is upstream, not yet released in the
  binding), and builds with CUDA only for your GPU's architecture. It takes several minutes.
- **NVIDIA GPU without `nvcc`**: it explains what to install (`nvidia-cuda-toolkit` on Debian/Ubuntu,
  `cuda` on Arch) and offers a CPU build, which works but is far too slow for real use.
- **No NVIDIA GPU**: CPU build.

It also needs a C/C++ compiler and CMake (`build-essential cmake` on Debian/Ubuntu). It installs into
JARVIS' venv, then checks that the module loads.

Only the Brain Server needs the engine. A relay (`ai server --relay URL`) or a CLI that talks to a
server never loads image models, so machines without a GPU need nothing.

`AI_SD_WORKER_PYTHON` points the worker at another Python (for example a venv where you built the
engine by hand). By default it uses the server's own Python.

## How it works

```
ai image / ai sprite / web / your app
          │  POST /api/v1/images/generations
          ▼
   relay (optional) ──forwards──▶ Brain Server
                                    │ BrainHub: one model on the GPU at a time
                                    ▼
                              sd_worker child process ──▶ stable-diffusion.cpp (CUDA)
```

**The chat model and the image model never share the GPU.** An image request unloads the chat
model first; the next chat request unloads the image model. If the chat model is busy, the image
request waits (default), refuses (`on_busy: "fail"`) or cancels that work (`on_busy: "force"`, CLI
`--force`). The idle unloader and `ai models unload` free either one, and the activity line shows
the image model while it works.

**The model runs in a child process** (`ai.core.images.sd_worker`), which talks to the server over
JSON lines. Ending the process frees all its GPU memory, a crash in the C++ code doesn't take the
server down, and the worker dies with the server (even mid-generation).

**VAE tiling.** The last stage (VAE decode) is what fills the GPU: about 6.7 GB at 1024x1024, a peak
of ~7.7 GB on an 8 GB card. By default (`"auto"`) the worker decodes in tiles, a bit slower but with
far less memory, when the GPU has less than 7500 MB free, for example while a speech-to-text model
holds part of it.

## ai image

```bash
ai image "a red fox in the snow"                  # image-<time>.png, through the local server
ai image "a red fox" -o fox.png --size 768x1024 --seed 42 -n 2
ai image "a red fox" --model images/flux2-klein-4b --server http://server-x:9999
ai image "same fox in a forest" --ref fox.png     # reference image (repeatable up to 4)
ai image --list                                   # the image models
```

| Option | Meaning |
|--------|---------|
| `-o FILE` | Output PNG (`-1`, `-2`… added with `-n`). |
| `--model NAME` | Image model config (default `images/z-image-turbo`). |
| `--size WxH` | 256 to 2048 per side, multiples of 16. |
| `--steps`, `--cfg`, `--seed`, `--negative` | Sampling; the defaults come from the model config. |
| `-n 1-4` | How many images. |
| `--ref IMAGE` | Reference image (PNG/JPEG/WebP, repeatable up to 4; defaults to `images/flux2-klein-4b`). |
| `--force` | Cancel what the chat model is doing instead of waiting. |
| `--server PORT\|URL` | Which server: a local server's port, or any server's URL. |

## ai sprite

`ai sprite` asks the server for images made for sprites, then turns them into real pixel art on the
client: a downscale to the art's pixel grid (k-centroid, so edges stay sharp), a transparent
background (flood fill from each frame's border), a reduced palette, and an Aseprite-style JSON
with frames and animation tags. Godot, Unity, Phaser and most engines import it.

Three modes:

| Mode | Model | Output |
|------|-------|--------|
| walk sheet (default) | `images/sprite-walk`: FLUX.2 klein base 4B + [pixel_spritesheet_4walk](https://huggingface.co/svntax-dev/pixel_spritesheet_4walk_small_lora_v1) | 4x4 sheet of 32x32 top-down frames: walk down/left/right/up (3 frames each), arms up, jump left/right, lying. One image, ~30 s. |
| `--single` | `images/pixel-art`: FLUX.2 klein 4B + [pixel-art-lora](https://huggingface.co/Limbicnation/pixel-art-lora) | One sprite (`--pixels 64` for its size). ~10 s. |
| `--table` | `images/pixel-art` | Side-view table, one row per action, 128x128 frames. ~6 s per frame. |

```bash
ai sprite "a knight in metal armor with a red plume"     # walk sheet
ai sprite "a witch" --ref witch.png --palette 16          # walk sheet of the character in an image
ai sprite "a slime monster" --single --pixels 64
ai sprite "a young warrior with a sword" --table          # idle, run, attack, jump
ai sprite "a warrior" --table --actions idle,walk,attack,hurt,die --mirror --cell 160 --height 120
ai sprite "my hero" --table --ref hero.png                # a table for your own character
```

### Sprite tables

1. A side-view **base character** is drawn first (768x768), or taken from `--ref`.
2. Each frame of each action is **its own image**, with the base as reference and a precise pose
   in the prompt. One image per pose keeps the frames different and complete; asking for a whole
   strip at once often skips or repeats frames.
3. The frames are **assembled**: cut out, scaled so a standing pose is `--height` pixels tall (the
   median of the first action), turned into real pixels, put with the feet on one ground line and
   centred on the legs (so a swung weapon doesn't shift the body), and given one shared palette.

Actions (4 poses each): `idle`, `walk`, `run`, `attack`, `jump`, `hurt`, `die`. Default:
`idle,run,attack,jump`. `--mirror` adds the same rows facing left, tagged `<action>_left`.

### Options

| Option | Meaning |
|--------|---------|
| `-o BASE` | Output base name (default: from the description). |
| `--ref IMAGE` | The character to draw (walk sheet or table). |
| `--palette N` | Colours (default 24; 32 for tables). |
| `--tolerance N` | Background removal tolerance (default 48; 40 for tables). |
| `--preview N` | Scale of the preview PNG (default 4; tables use half). |
| `--pixels N` | `--single`: sprite size. |
| `--table`, `--actions`, `--mirror`, `--cell N`, `--height N` | Tables (cell default 128, height 100). |
| `--seed`, `--steps`, `--model`, `--force`, `--server` | As in `ai image`. |

Files written:

| Mode | Files |
|------|-------|
| walk / single | `BASE.png` (the sheet), `BASE.json`, `BASE@4x.png`, `BASE-raw.png` (the model's image) |
| table | `BASE.png`, `BASE.json`, `BASE@2x.png`, `BASE.gif` (every animation playing), `BASE-raw/` (base and every frame) |

## HTTP API

Open like chat completions (trusted networks only). A relay forwards both routes to its Brain Server.

```
POST /api/v1/images/generations
  {prompt, model?, n?, size? | width?/height?, steps?, cfg_scale?, seed?, negative_prompt?,
   sample_method?, raw_prompt?, ref_images?: [base64], vae_tiling?: true|false|"auto",
   response_format?: "b64_json", on_busy?: wait|fail|force, client?}
-> {created, model, data: [{b64_json, seed}], width, height, steps, vae_tiling,
    timings: {load_s, generate_s}}

GET /api/v1/images/models
-> [{key, model_name, model_type, default, ...}]
```

- `raw_prompt: true` skips the model's `prompt_template`.
- `ref_images`: up to 4 PNG/JPEG/WebP images (base64 or data URLs, 8 MB each) the model uses as
  references, e.g. a character to keep consistent.
- Errors: 400 (bad request), 404 (unknown model), 409 (busy with `on_busy: "fail"`), 500 (engine).

```bash
curl -s http://server-x:9999/api/v1/images/generations -H 'Content-Type: application/json' \
  -d '{"prompt": "a lighthouse at dusk", "size": "1024x768"}' | jq -r '.data[0].b64_json' | base64 -d > out.png
```

## Image model configs

Image configs live in `system/models/images/` (shipped) or `user/models/images/` (yours, same name
wins). Shipped, all Apache 2.0:

| Config | Model | Defaults | Notes |
|--------|-------|----------|-------|
| `images/z-image-turbo` (default) | Z-Image-Turbo 6B, Q4_K | 1024², 8 steps | Best quality, good at text in images. |
| `images/flux2-klein-4b` | FLUX.2 klein 4B, Q8_0 | 1024², 4 steps | Faster; good with reference images. |
| `images/pixel-art` | klein 4B + pixel-art LoRA | 512², 4 steps | Sprites and tables. |
| `images/sprite-walk` | klein base 4B + 4walk LoRA | 512², 20 steps, cfg 5 | 4x4 walk sheets. |

```json
{
  "model_name": "z-image-turbo",
  "model_type": "sd_cpp",
  "model_properties": {
    "files": {
      "diffusion_model_path": {"repo_id": "leejet/Z-Image-Turbo-GGUF", "filename": "z_image_turbo-Q4_K.gguf"},
      "llm_path": {"repo_id": "unsloth/Qwen3-4B-Instruct-2507-GGUF", "filename": "Qwen3-4B-Instruct-2507-Q4_K_M.gguf"},
      "vae_path": {"repo_id": "Comfy-Org/Z-Image-Turbo", "filename": "split_files/vae/ae.safetensors"}
    },
    "engine_options": {"offload_params_to_cpu": true, "diffusion_flash_attn": true},
    "defaults": {"width": 1024, "height": 1024, "steps": 8, "cfg_scale": 1.0}
  }
}
```

| Key | Meaning |
|-----|---------|
| `files` | stable-diffusion-cpp-python's path arguments (`diffusion_model_path`, `llm_path`, `vae_path`, `clip_l_path`, `t5xxl_path`…): a local path or a Hugging Face file (`repo_id` + `filename`, downloaded into the HF cache once). |
| `engine_options` | Other `StableDiffusion` arguments (`offload_params_to_cpu`, `diffusion_flash_attn`, `keep_vae_on_cpu`, `flow_shift`…). An unknown key is refused. |
| `defaults` | What a request leaves out: `width`, `height`, `steps`, `cfg_scale`, `sample_method`, `negative_prompt`, `vae_tiling`, `vae_tiling_min_free_mb`. |
| `loras` | `[{"repo_id", "filename", "strength"}]` or `[{"path", "strength"}]`, applied to every image. |
| `prompt_template` | `"pixel art sprite, {prompt}, game asset"`: wraps every prompt (unless `raw_prompt`). |
| `ref_prompt_template` | Used instead when the request sends `ref_images`. |

## Performance

Measured on the reference Brain Server: RTX 4060 Laptop (8 GB), CUDA 13.4.

| Job | Time |
|-----|------|
| Model load (files cached) | 3–4 s |
| Z-Image-Turbo, 1024², 8 steps | ~24 s |
| FLUX.2 klein 4B, 1024², 4 steps | ~10 s |
| `ai sprite --single` | ~10 s |
| `ai sprite` walk sheet | 26–30 s |
| `ai sprite --table` (4 actions, 17 images) | ~110 s |

Swapping between the chat model and an image model costs one load of each.

## Troubleshooting

| Symptom | What to do |
|---------|------------|
| `The image engine (stable-diffusion.cpp) is not installed on this server` | `ai install` → Image generation, on the Brain Server. |
| `this server has no image generation (update it)` | The server is older than v3.37.0: update it. |
| Build fails in `argsort.cu` / `top-k.cu` | An installer older than v3.37.0, without the CUDA 13.x patch: update JARVIS and install again. |
| Build ends up CPU-only | `nvcc` missing: install the CUDA toolkit, then install again. |
| Out of GPU memory at the end of a generation | Set `"vae_tiling": true` in the request or the config's `defaults`, or lower the size. |
| Slow first request | It is downloading the model files (several GB); later ones start in seconds. |
| An image request waits a long time | The chat model is busy (an agent run); use `--force` / `on_busy: "force"` to cancel it. |
| Sprite background has holes or halos | Change `--tolerance` (lower keeps more of the character, higher removes more background). |

The worker's output goes to the server's log at debug level; the last lines come back in the error
when it fails.

## Status and roadmap

**v3.37.0 (first release):** `ai image`, `ai sprite` (walk sheet, single, table), the API, four
shipped configs, LoRAs and reference images, installer with the CUDA 13.x patch.

Known limits:

- Walk sheets: the walk-right row sometimes faces left; the back view loses detail.
- Tables: running can look like walking (the model resists dynamic poses); attack frame 4 is weak;
  frames are aligned by the feet, so a jump's height isn't in the sheet; a faint background halo
  can stay near limbs.
- Install builds from source (several minutes, needs `nvcc`).

Next (no dates):

- Prebuilt CUDA wheels, so install takes seconds and needs no toolkit.
- Sprite polish: mirror the walk-left row, jump offsets in the JSON, better poses, edge cleanup.
- Agent tools (`generate_image`, `make_sprite`), so pipelines and the TUI can draw.
- An images page in the web UI; image editing (img2img) with reference images.

## Code map

| File | Role |
|------|------|
| `core/images/image_config.py` | Image config parsing, request validation, the job sent to the worker. |
| `core/images/sd_worker.py` | Child process: loads the model, generates, VAE tiling decision. |
| `core/images/sd_cpp_engine.py` | Server side of the worker: start, load, generate, cancel, unload. |
| `core/images/sprites.py` | Pixelate, background removal, palette, walk/single layouts, tables, mirror, GIF, Aseprite JSON. |
| `modules/server/brain_hub.py` | `generate_image`: GPU exclusivity with the chat model, idle unload. |
| `modules/server/routers/images.py` | HTTP API and relay forwarding. |
| `cli/image.py`, `cli/sprite.py` | `ai image`, `ai sprite`. |
| `scripts/install_engines.py` | `sd_cpp` install: CUDA detection, source download and patch, build. |
| `assets/templates/system/models/images/` | Shipped image configs. |
