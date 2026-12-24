# 11. Images

The Brain Server can draw images on its GPU, next to the chat models: `ai image` for plain images,
`ai sprite` for pixel-art game sprites, the agent tools `generate_image` and `make_sprite` (also
`/image` and `/sprite` in the agent chat), the **Studio** page of the web UI, and an OpenAI-style
HTTP API for everything else. The
engine is [stable-diffusion.cpp](https://github.com/leejet/stable-diffusion.cpp) (through
stable-diffusion-cpp-python), with GGUF models small enough for an 8 GB GPU.

> This page grows with the feature. Last update: v3.50.0 (December 2026): pixel-art and sprite
> model suite (`pixel-art-z`, `pixel-art-xl`, `sprite-2x2`, `flux2-klein-9b`), `--base-model`, and
> consistent sprite tables. See [Status and roadmap](#status-and-roadmap) for what works, what
> doesn't yet and what's next.

- [Quick start](#quick-start)
- [Installing](#installing)
- [How it works](#how-it-works)
- [ai image](#ai-image)
- [ai sprite](#ai-sprite)
- [Reference images](#reference-images)
- [Agents and the agent chat](#agents-and-the-agent-chat)
- [Studio (web)](#studio-web)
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

Four modes:

| Mode | Model | Output |
|------|-------|--------|
| walk sheet (default) | `images/sprite-walk`: FLUX.2 klein base 4B + [pixel_spritesheet_4walk](https://huggingface.co/svntax-dev/pixel_spritesheet_4walk_small_lora_v1) | 4x4 sheet of 32x32 top-down frames: walk down/left/right/up (3 frames each), arms up, jump left/right, lying. One image, ~30 s. |
| `--single` | `images/pixel-art`: FLUX.2 klein 4B + [pixel-art-lora](https://huggingface.co/Limbicnation/pixel-art-lora) | One sprite (`--pixels 64` for its size). ~10 s. |
| `--table` | `images/pixel-art` | Side-view table, one row per action, 128x128 frames. ~6 s per frame. |
| `--rig` | `images/pixel-art` (one drawing) | Skeleton animation, one row per action, 64x64 frames. ~10 s in all. |

```bash
ai sprite "a knight in metal armor with a red plume"     # walk sheet
ai sprite "a witch" --ref witch.png --palette 16          # walk sheet of the character in an image
ai sprite "a slime monster" --single --pixels 64
ai sprite "a young warrior with a sword" --table          # idle, run, attack, jump
ai sprite "a warrior" --table --actions idle,walk,attack,hurt,die --mirror --cell 160 --height 120
ai sprite "a knight with a red plume" --table --base-model images/pixel-art-z --actions walk,jump,attack
ai sprite "my hero" --table --ref hero.png                # a table for your own character
ai sprite "an elf archer with a red bandana" --rig        # idle, walk, attack, jump
ai sprite "an old wizard in a blue robe" --rig --actions idle,walk,run,attack,jump,hurt --mirror
```

### Skeleton animation (`--rig`)

Tables ask the model for every frame, and the model doesn't keep a character the same from one
image to the next (a sword turns into a dagger, a shield comes and goes) nor knows how to use a
weapon (an archer stabs with the bow). `--rig` asks it for **one** drawing and builds the
animation in code:

1. **Parts** come from the description: the weapon (`bow`, `sword`, `staff` or none, from words
   like *archer*, *longbow*, *knight*, *wizard*, *mage*), a shield, headwear (*hood*, *hat*,
   *helmet*, *bandana*), the outfit (*robe*, *armor*, or a tunic), pointed ears (*elf*), a beard,
   long hair. Colour words name colours ("a **red** hood", "a long **blue** robe").
2. **Colours** come from the drawing (or `--ref`): hair or headwear from the top of the head, skin,
   the outfit and its second colour from the body, pants, boots. Colours named in the description
   win.
3. **Every frame** is the same parts on a skeleton (legs by joint angles, arms by two-bone IK),
   drawn with an outline and simple shading on a 64x64 cell, feet on one ground line. The
   character never changes, and every action has real poses: `idle` (breathing), `walk` and `run`
   (6 frames), `jump` (crouch, rise, apex, land), `hurt`, and an `attack` that fits the weapon: a
   bow is drawn (an arrow taken from the quiver, nocked, the string pulled back) and loosed, a sword
   wound up and swung with a slash trail, a staff raised and cast with a spark and a bolt, bare
   hands punch.

`BASE-look.json` lists the parts and colours found. The look is simpler than the model's drawings
(a small chibi body, flat colours with one shade): the trade for frames that never change.

#### Your own actions

The easiest way: the Studio's **Edit actions** (web). Pick an action, pick a frame, move the
sliders (legs, hands, body, the weapon's angle, the bow's string and arrow, cloth, effects)
and the Brain Server redraws it as you go, playing or one frame at a time, on a generic character or
on any of your skeleton sprites. Frames are shared by every weapon unless a weapon gets its own
("Own frames for"). **Save** writes your file; saving a built-in action makes your copy, which
replaces it, and **Restore built-in** deletes that copy. **New action** and **Copy as…** start
from scratch or from the action open. The files below are what it writes; you can also edit them
by hand.

Actions are JSON files, not code. The built-in ones are in the package
(`src/ai/core/images/rig/actions/*.json`); your own go in **`<user>/sprites/actions/`** on the
machine that draws (the Brain Server; `ai sprite --list-actions` prints the folder). A file adds an
action, or replaces the built-in action of its name. Copy a built-in file to start. The folder is created
the first time with a README and `wave.json.example` (rename it to `wave.json` to try it). They are read
on every job, so a change needs no restart; a broken file is skipped and `--list-actions` (and
`GET /api/v1/studio/rig-actions`) says why. The Studio lists them in the rig mode.

```json
{
  "name": "wave",
  "description": "Waves hello",
  "frame_ms": 150,
  "default": false,
  "order": 70,
  "frames": [
    {"weapon_hand": [6, -8, -1], "tilt": -20},
    {"weapon_hand": [8, -9, -1], "tilt": 10, "flutter": 1}
  ],
  "weapons": {"bow": [ ... ]}
}
```

`frames` is used for every weapon unless `weapons` has its own frames for it (`bow`, `sword`,
`staff`, `none`); at most 16 frames. `default` actions are drawn when none are asked for; `order`
places the row (built-ins 10 to 60). Every pose key is optional:

| Key | Value |
|---|---|
| `near_leg`, `far_leg` | `[thigh angle, knee bend]` in degrees: 0 straight down, + forward |
| `weapon_hand`, `other_hand` | `[x, y]` from the shoulder, in pixels (y down); the elbow always bends the human way (a third value, from older files, is ignored) |
| `tilt` / `weapon_angle` | the weapon's angle relative to how it rests / absolute (0 up, 90 forward) |
| `lean`, `lift` | body forward (+) or back; feet off the ground (pixels) |
| `string`, `arrow` | bow: string pulled to the other hand; `"nocked"` or the arrow's x in flight |
| `other_arm_front` | draw the other arm in front of the body |
| `flutter` | 1: cloth and hair blown back |
| `effect` | `slash`, `spark`, `bolt` or `flash` |

### Sprite tables

1. A side-view **base character** is drawn first (768x768), or taken from `--ref`. Pass
   `--base-model images/pixel-art-z` to draw a higher-detail 16/32-bit base character automatically
   before animating the frames.
2. Each frame of each action is **its own image**, with the base as reference and a distinct pose
   in the prompt. All 4 frames of an action share one seed (different actions use different seeds),
   which keeps facing direction, proportions and weapons locked across the action while the pose
   prompts drive the motion.
3. The frames are **assembled**: cut out (with the light fringe at the edges trimmed), scaled so a
   standing pose is `--height` pixels tall (the median of the first action), with a per-frame size
   correction (at most -15%/+20%) when the model drew a pose smaller or bigger, turned into real
   pixels at an exact size, put with the feet on one ground line (jump frames lifted into an arc)
   and centred on the torso (so jumps and lunges keep the core steady), and given one shared palette.
4. **Cleanup**: colour speckle (a pixel no neighbour shares, close to what most of them share)
   takes its neighbours' colour, and stray islands of a few pixels are removed. Walk and single
   sheets get the same cleanup.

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
| `--rig`, `--actions`, `--mirror` | Skeleton animation (actions: idle, walk, run, attack, jump, hurt and your own files; default idle, walk, attack, jump). |
| `--list-actions` | List the skeleton actions (built in and yours) and the folder for your own. |
| `--seed`, `--steps`, `--model`, `--base-model`, `--force`, `--server` | As in `ai image`; `--base-model` draws the base character of `--table` / `--rig` with another model (e.g. `images/pixel-art-z`). |

Files written:

| Mode | Files |
|------|-------|
| walk / single | `BASE.png` (the sheet), `BASE.json`, `BASE@4x.png`, `BASE-raw.png` (the model's image) |
| table | `BASE.png`, `BASE.json`, `BASE@2x.png`, `BASE.gif` (every animation playing), `BASE-raw/` (base and every frame) |
| rig | `BASE.png`, `BASE.json`, `BASE@4x.png`, `BASE.gif`, `BASE-look.json` (parts and colours), `BASE-raw/base.png` (the drawing) |

## Reference images

A reference image is an image the model looks at while it draws: the character to keep, the style
to follow, or the picture to change ("the same fox, now in a forest"). Every client sends them the
same way, as `ref_images` in the image request (up to 4, PNG/JPEG/WebP, 8 MB each):

| Client | How |
|--------|-----|
| `ai image` | `--ref fox.png` (repeatable) |
| `ai sprite` | `--ref hero.png`: the character of a walk sheet, or the base character of a table |
| agent tools | `generate_image(ref_images=[...])`, `make_sprite(ref_image=...)`: project files |
| agent chat | `@fox.png` in `/image` or `/sprite` |
| Studio | drop, paste or pick files, or "Use as reference" on a gallery item |

- Not every model uses them: FLUX.2 klein does (`images/flux2-klein-4b`, `images/pixel-art`,
  `images/sprite-walk`), Z-Image-Turbo does not. A config says so with
  `"supports_ref_images": true|false` in `model_properties`; `GET /api/v1/images/models` returns it.
  A request with references for a model that declares `false` gets a 400 instead of silently
  ignoring them.
- A request with references and no `model` uses `images/flux2-klein-4b` (decided on the server, so
  every client gets it).
- With references the config's `ref_prompt_template` wraps the prompt instead of `prompt_template`.
- A reference can also be a Studio asset, `asset:<id>` (its main image) or `asset:<id>/<file>`: the
  Brain Server reads it from its gallery, so the web never sends the same image twice and a sprite
  table (17 images) doesn't carry the character 17 times.

## Agents and the agent chat

The `images` tool category (`TOOLS_IMAGES_ENABLED`, on by default; in the `default` pipeline) gives
agents two tools. Both save their files inside the project and read references from it.

| Tool | What it does |
|------|--------------|
| `generate_image(prompt, path?, size?, ref_images?, model?, count?, seed?, negative_prompt?)` | Draws and saves PNGs (default `images/<prompt>.png`). |
| `make_sprite(description, mode?, path?, actions?, mirror?, ref_image?, pixels?, palette?, seed?)` | `walk`, `single` or `table`, as `ai sprite`: sheet, Aseprite JSON, preview, GIF, raw drawings (default `sprites/<description>`). |

They draw on `IMAGES_SERVER` when set, else on the relay's Brain Server (`SERVER_RELAY_URL`), else
on the local server. They need no approval: they only write new files in the project.

In the agent chat (`ai agent`):

```
/image a red fox in the snow
/image the same fox in a forest @images/a-red-fox-in-the-snow.png
/sprite a knight with a red plume                  walk sheet
/sprite single a slime monster
/sprite table idle,run,attack mirror a young warrior @hero.png
```

They run in the background (the chat stays usable) and print the same line as an agent's tool call,
with the files written. `@image.png` in a normal message tells the agent the image is there and how
to pass it to the tools (its bytes are not pasted into the prompt).

**Limit:** an agent run that executes *on the Brain Server itself* (its own web page, not through a
relay) holds its chat model for the whole run, so an image could never take the GPU: the tools fail
at once with a message saying so. Agents in `ai agent`, or in the web through a relay, call the
Brain Server per step and draw normally.

## Studio (web)

The web UI's **Studio** page (`#/studio`) draws images and sprites as background jobs on the
Brain Server and keeps the results in a gallery there:

- Four modes: Image, Walk sheet, Single sprite, Animation table (actions, mirror, palette, size).
- References: drop, paste or choose files (uploaded once, as gallery items), or "Use as reference"
  on any gallery item.
- A job shows what it draws (`run 2/4 · image 6 of 17`) and can be cancelled; leaving the page
  doesn't stop it, and coming back follows it again.
- The viewer zooms images and sheets pixel-sharp and plays each animation of a sprite (the
  Aseprite tags); every file can be downloaded; "Draw again" fills the form with what drew the item.
- The gallery lives on the Brain Server, in `user/studio/<id>/` (the files and a `meta.json` with
  prompt, model, seed and settings). A relay forwards the Studio's calls, so every machine sees the
  same gallery; to work directly on the Brain Server, open its own URL.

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
-> [{key, model_name, model_type, default, supports_ref_images, ...}]
```

The Studio (API level 13), forwarded by relays like the routes above:

```
POST   /api/v1/studio/jobs              {kind: "image"|"sprite", prompt, ...} -> 202 {id, status, ...}
GET    /api/v1/studio/jobs              recent jobs
GET    /api/v1/studio/jobs/{id}         {status: queued|running|done|failed|cancelled,
                                         progress: {stage, done, total, action?, index?, count?},
                                         asset_id?, error?, elapsed_s}
POST   /api/v1/studio/jobs/{id}/cancel  a queued job at once, a sprite between two images
GET    /api/v1/studio/assets?kind=      the gallery, newest first
POST   /api/v1/studio/assets            {image: base64 | data URL, name?} -> an upload asset
GET    /api/v1/studio/assets/{id}       {id, kind, main, preview, files, prompt, model, seed, params, refs, summary}
GET    /api/v1/studio/assets/{id}/image its main image
GET    /api/v1/studio/assets/{id}/files/{name}
DELETE /api/v1/studio/assets/{id}
GET    /api/v1/studio/rig-actions       {actions: [{name, description, frames, weapons, weapon_frames, frame_ms, default, source}], defaults, errors}
GET    /api/v1/studio/rig-actions/{name}   the action's file as data, with source and overrides_system
PUT    /api/v1/studio/rig-actions/{name}   {description, frame_ms, default, order, frames, weapons}: save the user's file
DELETE /api/v1/studio/rig-actions/{name}   delete the user's file (a built-in one of that name comes back)
POST   /api/v1/studio/rig-actions/preview  {action, weapon, asset_id?} -> {frames: [PNG base64], frame_ms, own_frames}
```

Image jobs take the fields of `/images/generations`; sprite jobs take `mode` (walk, single,
table), `ref`, `pixels`, `palette`, `tolerance`, `preview`, `seed`, `steps`, `model`, `actions`,
`cell`, `height`, `mirror`. Jobs run one at a time (they share the GPU) and the last 50 finished
ones are remembered until the server restarts; the assets stay.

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
wins). Shipped (Apache 2.0, except `pixel-art-xl` which is OpenRAIL):

| Config | Model | Defaults | Notes |
|--------|-------|----------|-------|
| `images/z-image-turbo` (default) | Z-Image-Turbo 6B, Q4_K | 1024², 8 steps | Best quality, good at text in images. |
| `images/flux2-klein-4b` | FLUX.2 klein 4B, Q8_0 | 1024², 4 steps | Faster; good with reference images. |
| `images/flux2-klein-9b` | FLUX.2 klein 9B, Q3_K_M | 512², 4 steps | Higher-detail 9B reference model (`keep_clip_on_cpu`, `vae_tiling`). |
| `images/pixel-art` | klein 4B + pixel-art LoRA | 512², 4 steps | Fast sprites and tables (with ref images). |
| `images/pixel-art-z` | Z-Image-Turbo + pixel-art LoRA | 1024², 8 steps | Crisp 16-bit/32-bit pixel art scenes, icons and characters. |
| `images/pixel-art-xl` | SDXL 1.0 (Q8_0) + pixel-art-xl LoRA | 1024², 20 steps, cfg 7 | Classic indie/RPG pixel art, items and tilesets (8x downscalable). |
| `images/sprite-walk` | klein base 4B + 4walk LoRA | 512², 20 steps, cfg 5 | 4x4 walk sheets. |
| `images/sprite-2x2` | klein 4B + 2x2 spritesheet LoRA | 512², 4 steps | 2x2 multi-angle sprite sheets (with or without `--ref`). |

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

### Choosing a pixel-art or sprite model

| Goal | Recommended command / model |
|------|-----------------------------|
| High-detail 16/32-bit character, icon or isometric scene | `ai image "..." --model images/pixel-art-z` |
| Authentic indie/RPG items & top-down tilesets (8× downscalable) | `ai image "..." --model images/pixel-art-xl` |
| 2×2 multi-angle character turnaround (front/back/left/right) | `ai image "..." --model images/sprite-2x2 --ref hero.png` |
| Fast 64×64 transparent sprite icon | `ai sprite "..." --single` (or `--model images/pixel-art-z` for more detail) |
| 4×4 top-down RPG walk sheet | `ai sprite "..."` (or add `--ref hero.png`) |
| Side-view animation table (`walk`, `jump`, `attack`…) | `ai sprite "..." --table --base-model images/pixel-art-z --actions walk,jump,attack` |
| 100% consistent skeleton animation | `ai sprite "..." --rig --actions walk,jump,attack` |
| Higher-detail `--ref` editing / scene placement | `ai image "..." --model images/flux2-klein-9b --ref hero.png` |

## Performance

Measured on the reference Brain Server: RTX 4060 Laptop (8 GB), CUDA 13.4 (with `jarvis-stt` holding ~2 GB VRAM, leaving ~5.5 GB free for image models; `flux2-klein-9b` and `pixel-art-xl` use `keep_clip_on_cpu: true` and `vae_tiling: true` to fit cleanly inside that budget).

| Job | Time |
|-----|------|
| Model load (files cached) | 3–4 s |
| Z-Image-Turbo, 1024², 8 steps | ~24 s |
| FLUX.2 klein 4B, 1024², 4 steps | ~10 s |
| `images/pixel-art-z`, 1024², 8 steps | ~34 s |
| `images/pixel-art-xl`, 1024², 20 steps | ~45 s |
| `images/sprite-2x2`, 512², 4 steps (with `--ref`) | ~6 s |
| `images/flux2-klein-9b`, 512², 4 steps (with `--ref`) | ~25 s |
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
  can stay near limbs. (Most of this was addressed in v3.46.0, below.)
- Install builds from source (several minutes, needs `nvcc`).

**v3.45.0:** reference images everywhere (`supports_ref_images`, `asset:<id>`, refs default to
klein on the server), the sprite pipeline moved into `core/images/sprite_jobs.py` (shared by the
CLI, the agents and the Studio; walk sheets also get a GIF), agent tools `generate_image` and
`make_sprite`, `/image` and `/sprite` in the agent chat, the Studio API and the web Studio page.

**v3.46.0 (sprite polish):** items stay the same across a table (the description and an "exact
same items" rule in every frame prompt, a strict side profile), sharper run poses, the light fringe
trimmed before pixelation, colour speckle and stray islands cleaned, per-frame size correction, jump
frames lifted into an arc, the walk-right row always the walk-left row mirrored, and the GIF plays
pingpong tags as the Studio player does. The 4th column of a walk sheet is a separate pose
(`arms_up`, `jump_left`, `jump_right`, `lying`), not a walk frame.

**v3.46.1:** items stay in the same hand and on the same side in every frame; stronger attack poses
(wind-up, slash, lunge with the shield kept, recovery). Checked on seeds 7, 42, 123 and 999.
v3.46.2: the wind-up keeps the shield; the last run frame swings the weapon back. Still seen
now and then: a ghost second blade in one frame (seed-dependent; draw again with another seed).
v3.46.3: the prompts never name an item (naming a shield drew one on characters without it).

**v3.47.0:** skeleton animation (`--rig`, the Studio's "Skeleton animation", `make_sprite` mode `rig`,
`/sprite rig`): one drawing, then every frame posed in code, attacks per weapon. Tables also lose
the background shut in by the character (inside a bow, between the legs).

**v3.48.0:** skeleton actions are JSON files: add or change them in `<user>/sprites/actions/`
without code; `ai sprite --list-actions`, `GET /api/v1/studio/rig-actions`, the Studio lists the
server's actions; each action keeps its own frame time in the sheet's JSON.

**v3.49.0:** the Studio's action editor: pose frames with sliders while the Brain Server draws them,
on a generic character or one of your skeleton sprites; save, copy, restore built-ins.

**v3.50.0:** four new shipped image configs (`images/pixel-art-z`, `images/pixel-art-xl`,
`images/sprite-2x2`, `images/flux2-klein-9b`), `--base-model` in `ai sprite` to draw `--table` /
`--rig` base characters with a higher-detail model, and consistent sprite tables (shared seed per
action, purely positive frame prompts with 4 distinct poses per action, torso horizontal anchoring).

Next (no dates):

- Prebuilt CUDA wheels, so install takes seconds and needs no toolkit.
- Sprite polish: jump offsets in the JSON.
- Image editing proper: `init_image` + `strength` (img2img) and masks (inpainting).
- Images inside agent runs on the Brain Server itself (lend the run's GPU to the image model).
- Inline previews in the agent chat on terminals that show images (kitty, sixel).

## Code map

| File | Role |
|------|------|
| `core/images/image_config.py` | Image config parsing, request validation, the job sent to the worker. |
| `core/images/sd_worker.py` | Child process: loads the model, generates, VAE tiling decision. |
| `core/images/sd_cpp_engine.py` | Server side of the worker: start, load, generate, cancel, unload. |
| `core/images/sprites.py` | Pixelate, background removal, palette, walk/single layouts, tables, mirror, GIF, Aseprite JSON. |
| `core/images/sprite_cleanup.py` | Despeckle, stray islands, edge fringe, enclosed background, exact-size downscale. |
| `core/images/rig/` | Skeleton animation: canvas (layers, outline, shade), skeleton (FK/IK, Pose), look (parts and colours), parts, actions (JSON action files: `actions/*.json` built in, `<user>/sprites/actions` yours), editor (save, delete, preview for the Studio), poses, render. |
| `core/images/sprite_jobs.py` | The sprite pipeline (walk, single, table) on any `draw` function: CLI, tools, Studio. |
| `modules/server/routers/studio.py` | Studio API and relay forwarding. |
| `modules/server/services/studio_jobs.py` | Background jobs (one worker thread), progress, cancel. |
| `modules/server/services/studio_store.py` | The gallery in `user/studio/`, uploads, `asset:` references. |
| `tools/images/` | Agent tools `generate_image`, `make_sprite`. |
| `agents/chat_ui/image_commands.py` | `/image` and `/sprite` in the agent chat. |
| `modules/server/brain_hub.py` | `generate_image`: GPU exclusivity with the chat model, idle unload. |
| `modules/server/routers/images.py` | HTTP API and relay forwarding. |
| `cli/image.py`, `cli/sprite.py` | `ai image`, `ai sprite`. |
| `scripts/install_engines.py` | `sd_cpp` install: CUDA detection, source download and patch, build. |
| `assets/templates/system/models/images/` | Shipped image configs. |
