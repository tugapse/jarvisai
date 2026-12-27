# 11. Images

The Brain Server can draw images on its GPU, next to the chat models: `ai image` on the command
line, the agent tool `generate_image` (also `/image` in the agent chat), the **Studio** page of
the web UI, and an OpenAI-style HTTP API for everything else. The engine is
[stable-diffusion.cpp](https://github.com/leejet/stable-diffusion.cpp) (through
stable-diffusion-cpp-python), with GGUF models small enough for an 8 GB GPU.

- [Quick start](#quick-start)
- [Installing](#installing)
- [How it works](#how-it-works)
- [ai image](#ai-image)
- [Reference images](#reference-images)
- [Agents and the agent chat](#agents-and-the-agent-chat)
- [Studio (web)](#studio-web)
- [HTTP API](#http-api)
- [Image model configs](#image-model-configs)
- [Performance](#performance)
- [Troubleshooting](#troubleshooting)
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
ai image / web / your app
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

## Reference images

A reference image is an image the model looks at while it draws: the character to keep, the style
to follow, or the picture to change ("the same fox, now in a forest"). Every client sends them the
same way, as `ref_images` in the image request (up to 4, PNG/JPEG/WebP, 8 MB each):

| Client | How |
|--------|-----|
| `ai image` | `--ref fox.png` (repeatable) |
| agent tool | `generate_image(ref_images=[...])`: project files |
| agent chat | `@fox.png` in `/image` |
| Studio | drop, paste or pick files, or "Use as reference" on a gallery item |

- Not every model uses them: FLUX.2 klein does (`images/flux2-klein-4b`, `images/pixel-art`),
  Z-Image-Turbo does not. A config says so with `"supports_ref_images": true|false` in
  `model_properties`; `GET /api/v1/images/models` returns it. A request with references for a model
  that declares `false` gets a 400 instead of silently ignoring them.
- A request with references and no `model` uses `images/flux2-klein-4b` (decided on the server, so
  every client gets it).
- With references the config's `ref_prompt_template` wraps the prompt instead of `prompt_template`.
- A reference can also be a Studio asset, `asset:<id>` (its main image) or `asset:<id>/<file>`: the
  Brain Server reads it from its gallery, so the web never sends the same image twice.

## Agents and the agent chat

The `images` tool category (`TOOLS_IMAGES_ENABLED`, on by default; in the `default` pipeline) gives
agents the `generate_image` tool. It saves files inside the project and reads references from it.

| Tool | What it does |
|------|--------------|
| `generate_image(prompt, path?, size?, ref_images?, model?, count?, seed?, negative_prompt?)` | Draws and saves PNGs (default `images/<prompt>.png`). |

It draws on `IMAGES_SERVER` when set, else on the relay's Brain Server (`SERVER_RELAY_URL`), else
on the local server. It needs no approval: it only writes new files in the project.

In the agent chat (`ai agent`):

```
/image a red fox in the snow
/image the same fox in a forest @images/a-red-fox-in-the-snow.png
```

It runs in the background (the chat stays usable) and prints the same line as an agent's tool call,
with the files written. `@image.png` in a normal message tells the agent the image is there and how
to pass it to `generate_image` (its bytes are not pasted into the prompt).

**Limit:** an agent run that executes *on the Brain Server itself* (its own web page, not through a
relay) holds its chat model for the whole run, so an image could never take the GPU: the tool fails
at once with a message saying so. Agents in `ai agent`, or in the web through a relay, call the
Brain Server per step and draw normally.

## Studio (web)

The web UI's **Studio** page (`#/studio`) draws images as background jobs on the Brain Server and
keeps the results in a gallery there:

- References: drop, paste or choose files (uploaded once, as gallery items), or "Use as reference"
  on any gallery item.
- A job shows its progress and can be cancelled; leaving the page doesn't stop it, and coming back
  follows it again.
- The viewer zooms images, lists every file to download, and "Draw again" fills the form with what
  drew the item.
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
POST   /api/v1/studio/jobs              {kind: "image", prompt, ...} -> 202 {id, status, ...}
GET    /api/v1/studio/jobs              recent jobs
GET    /api/v1/studio/jobs/{id}         {status: queued|running|done|failed|cancelled,
                                         progress: {stage, done, total},
                                         asset_id?, error?, elapsed_s}
POST   /api/v1/studio/jobs/{id}/cancel  cancel a queued job
GET    /api/v1/studio/assets?kind=      the gallery, newest first
POST   /api/v1/studio/assets            {image: base64 | data URL, name?} -> an upload asset
GET    /api/v1/studio/assets/{id}       {id, kind, main, preview, files, prompt, model, seed, params, refs, summary}
GET    /api/v1/studio/assets/{id}/image its main image
GET    /api/v1/studio/assets/{id}/files/{name}
DELETE /api/v1/studio/assets/{id}
```

Image jobs take the fields of `/images/generations`. Jobs run one at a time (they share the GPU)
and the last 50 finished ones are remembered until the server restarts; the assets stay.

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
| `images/flux2-klein-base-4b` | FLUX.2 klein base 4B, Q8_0 | 1024², 20 steps, cfg 4 | Undistilled base model; multi-reference editing with full CFG and negative prompts. |
| `images/flux2-klein-9b` | FLUX.2 klein 9B, Q3_K_M | 512², 4 steps | Higher-detail 9B reference model (`keep_clip_on_cpu`, `vae_tiling`). |
| `images/flux2-klein-base-9b` | FLUX.2 klein base 9B, Q3_K_M | 512², 20 steps, cfg 4 | Undistilled 9B base model; multi-reference editing with full CFG (`keep_clip_on_cpu`, `vae_tiling`). |
| `images/flux1-kontext-dev` | FLUX.1 Kontext [dev] 12B, Q3_K_M | 768², 20 steps | Instruction-based reference image editing (`keep_clip_on_cpu`, `vae_tiling`). |
| `images/qwen-image-edit-2511` | Qwen-Image-Edit-2511 20B, Q2_K + Lightning 4-step LoRA | 512², 4 steps | VLM-backed instruction and multi-reference image editing (`llm_vision_path`, `qwen_image_zero_cond_t`). |
| `images/pixel-art` | klein 4B + pixel-art LoRA | 512², 4 steps | Fast pixel art (with ref images). |
| `images/pixel-art-z` | Z-Image-Turbo + pixel-art LoRA | 1024², 8 steps | Crisp 16-bit/32-bit pixel art scenes, icons and characters. |
| `images/pixel-art-xl` | SDXL 1.0 (Q8_0) + pixel-art-xl LoRA | 1024², 20 steps, cfg 7 | Classic indie/RPG pixel art, items and tilesets (8x downscalable). |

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
| `prompt_template` | Wraps every prompt (unless `raw_prompt`). |
| `ref_prompt_template` | Used instead when the request sends `ref_images`. |

## Performance

Measured on the reference Brain Server: RTX 4060 Laptop (8 GB), CUDA 13.4 (with `jarvis-stt` holding ~2 GB VRAM, leaving ~5.5 GB free for image models; `flux2-klein-9b` and `pixel-art-xl` use `keep_clip_on_cpu: true` and `vae_tiling: true` to fit cleanly inside that budget).

| Job | Time |
|-----|------|
| Model load (files cached) | 3–4 s |
| Z-Image-Turbo, 1024², 8 steps | ~24 s |
| FLUX.2 klein 4B, 1024², 4 steps | ~10 s |
| `images/pixel-art-z`, 1024², 8 steps | ~34 s |
| `images/pixel-art-xl`, 1024², 20 steps | ~45 s |
| `images/flux2-klein-9b`, 512², 4 steps (with `--ref`) | ~25 s |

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

The worker's output goes to the server's log at debug level; the last lines come back in the error
when it fails.

## Code map

| File | Role |
|------|------|
| `core/images/image_config.py` | Image config parsing, request validation, the job sent to the worker. |
| `core/images/sd_worker.py` | Child process: loads the model, generates, VAE tiling decision. |
| `core/images/sd_cpp_engine.py` | Server side of the worker: start, load, generate, cancel, unload. |
| `modules/server/routers/studio.py` | Studio API and relay forwarding. |
| `modules/server/services/studio_jobs.py` | Background jobs (one worker thread), progress, cancel. |
| `modules/server/services/studio_store.py` | The gallery in `user/studio/`, uploads, `asset:` references. |
| `tools/images/` | Agent tool `generate_image`. |
| `agents/chat_ui/image_commands.py` | `/image` in the agent chat. |
| `modules/server/brain_hub.py` | `generate_image`: GPU exclusivity with the chat model, idle unload. |
| `modules/server/routers/images.py` | HTTP API and relay forwarding. |
| `cli/image.py` | `ai image`. |
| `scripts/install_engines.py` | `sd_cpp` install: CUDA detection, source download and patch, build. |
| `assets/templates/system/models/images/` | Shipped image configs. |
