# 6. Models

JARVIS talks to models through one common interface, so the same chat, tasks and agents work with
a local GGUF file, Ollama, Hugging Face Transformers, a cloud API, or another JARVIS.

- [Providers](#providers)
- [Model configs](#model-configs)
- [Choosing a model](#choosing-a-model)
- [Which model for what](#which-model-for-what)
- [Provider details](#provider-details)
- [When the model doesn't fit in the GPU](#when-the-model-doesnt-fit-in-the-gpu)
- [Adding a provider](#adding-a-provider)
- [Code map](#code-map)

---

## Providers

| `model_type` | Runs | Engine to install (`ai install`) | Needs |
|--------------|------|---------------------------------|-------|
| `gguf` | Locally, with llama.cpp | Llama-CPP GGUF | A GGUF file (downloaded from Hugging Face automatically). GPU optional. |
| `ollama` | On an Ollama server | Ollama (Local API) | Ollama running (local or on your network). |
| `causal_lm` | Locally, with Hugging Face Transformers | Transformers (HF) | PyTorch; a GPU for anything but small models. |
| `openai` | OpenAI or any OpenAI-compatible API (incl. Azure) | OpenAI (Cloud API) | An API key. |
| `gemini` | Google Gemini (API key or Vertex AI) | Gemini (API Key & Vertex AI) | An API key, or Google Cloud credentials. |
| `jarvis` | On a JARVIS Brain Server | Neural Link (Tiny PC Client) | A Brain Server reachable over HTTP. |
| `sd_cpp` | Image generation on the Brain Server, with stable-diffusion.cpp | Image generation (stable-diffusion.cpp) | An NVIDIA GPU and the CUDA toolkit (nvcc) to build it. See [Image models](#image-models). |

If a config uses an engine that isn't installed, JARVIS stops with a message telling you to run
`ai install`. What's installed is recorded in `installed_engines.json` next to the app.

## Model configs

A model config is a JSON file that says which model to load and how:

```json
{
  "model_name": "gemma4",
  "model_type": "gguf",
  "model_properties": {
    "model_repo_id": "unsloth/gemma-4-E4B-it-GGUF",
    "gguf_filename": "gemma-4-E4B-it-Q4_K_M.gguf",
    "n_gpu_layers": -1,
    "n_ctx": 35000,
    "max_new_tokens": 12096,
    "temperature": 0.8,
    "top_p": 0.8,
    "top_k": 50,
    "presence_penalty": 0,
    "frequency_penalty": 0
  }
}
```

- `model_name`: the model's name for the provider (a GGUF label, an Ollama tag, a Hugging Face id,
  an API model name…).
- `model_type`: one of the [providers](#providers).
- `model_properties`: generation settings plus provider-specific keys.

**Common properties:**

| Property | Default | Description |
|----------|---------|-------------|
| `temperature` | `0.5` | Randomness. Agents usually do better low (0.1–0.3). |
| `top_p`, `top_k` | `0.95`, `50` | Sampling limits. |
| `max_new_tokens` | `2048` | Longest answer. Also the output reserve the Context Sentinel keeps free. |
| `presence_penalty`, `frequency_penalty` | provider default | Discourage repetition. `0` turns them off; Qwen 3.5 without thinking asks for `presence_penalty` 1.5. |
| `n_ctx` | provider default | Context window. Used by the Context Sentinel to know when to compress. |
| `enable_thinking` | `true` | Let reasoning models think (when the provider supports it). |
| `format` | — | Output format hint (e.g. JSON), when the provider supports it. |

**Where configs live:** `user/models/` (yours) and `system/models/` (shipped). A user config wins
over a system one with the same name. Subfolders are fine.

```bash
./run.sh models list                    # what's available
./run.sh --model agents/lite -m "hi"      # use one for this run (.json optional)
./run.sh models generate my-model --type gguf   # write a starting config
```

The default model is `MODEL_CONFIG_NAME` in `config.json` (initially `default.json`).

`ai models generate` writes the new file to `user/models/`; it refuses to replace an existing one
unless you add `--force`.

**Load and unload on the local server.** With a JARVIS server running on this machine
(`ai server` or `ai service`), you can choose what it holds in the GPU from the terminal:

```bash
./run.sh models status                  # what it has loaded and what it is doing
./run.sh models load agents/gemma4-gguf # load now; another loaded model is swapped out
./run.sh models unload                  # free the GPU/RAM
```

If the loaded model is busy (a chat or an agent run), `load` waits until it's free. `--no-wait`
gives up instead, and `--force` cancels that work and swaps. When several servers are running,
pick one with `--server PORT`. No pairing is needed (see
[the local CLI token](07-server.md#the-local-cli-token)). The server's idle unload
(`SERVER_IDLE_UNLOAD_MINUTES`) still applies to a model loaded this way.

**Shipped configs** (in `system/models/`):

| Folder | Configs |
|--------|---------|
| (root) | `default` (Gemma 4 E4B GGUF), `jarvis-remote` |
| `agents/` | `default`, `flash`, `lite`, `gemma4-gguf`, `gemma4-26b-gguf`, `gemma4-100k`, `gemma4-kb`, `qwen36-35b-gguf` |
| `chat/` | `default` |
| `other/` | DeepSeek R1, Gemini (2.5, 2.5 Pro, flash), Gemma (GGUF and HF), Llama 3.1, Qwen 3 (GGUF CPU/GPU, HF), `jarvis-remote` |

## Choosing a model

Some practical rules:
- **Context window matters for agents.** Tool results, knowledge and history fill it fast. Aim for
  30k+ tokens (`n_ctx`) for agent work; the Context Sentinel compresses when it gets close.
- **Small models (≤ 8B)** handle chat and tasks fine. For agents, use the `small` pipeline (each
  agent has fewer tools) and keep `AGENT_TOOL_CATEGORIES` on.
- **Agents want low temperature** (0.1–0.3): they must follow the XML format and copy text exactly
  for `patch_file`.
- **Vision**: images (`-i`) need a vision-capable model; for GGUF, also its `mmproj_filename`.
- **One GPU, several uses**: when a Brain Server runs on the same machine, the CLI uses it
  automatically instead of loading a second copy (see
  [Server](07-server.md#the-cli-uses-a-running-server-automatically)); for a server on another
  machine, use a `jarvis` config.

## Which model for what

Notes from real use. Each model is better at some things; this table grows over time.

| Model | Config | Good at | Weak at | Context / VRAM notes |
|-------|--------|---------|---------|----------------------|
| Gemma 4 E4B (GGUF Q4_K_M) | `default`, `agents/gemma4-gguf` | *to fill in* | | |
| Gemma 4 26B (GGUF) | `agents/gemma4-26b-gguf` | | | |
| Qwen 3.6 35B (GGUF) | `agents/qwen36-35b-gguf` | | | |
| Gemini flash | `agents/flash` | | | |
| DeepSeek R1 (GGUF) | `other/deepseek/...` | | | |

## Provider details

### gguf (llama.cpp)

| Property | Description |
|----------|-------------|
| `model_repo_id` | Hugging Face repository with the GGUF file. |
| `gguf_filename` | The file in that repo (required). Downloaded on first use and cached by Hugging Face. |
| `mmproj_filename` | Optional vision projector in the same repo; enables images. |
| `n_gpu_layers` | Layers on the GPU. `-1` = all, `0` = CPU only. |
| `n_ctx` | Context window (default 2048 if not set; set it). |
| `type_k`, `type_v` | KV cache type (ggml type number, e.g. `8` = q8_0): about half the context memory of the f16 default, so more layers fit on the GPU. `type_v` needs flash attention (on by default). |
| `verbose` | llama.cpp logging. |
| `enable_thinking` | Passed to the model's chat template on every request (e.g. Qwen 3.x). Only when set: without it the template decides (Qwen 3.5 doesn't think, Qwen 3 does). |
| `chat_template_kwargs` | Any other chat template variables, e.g. `{"enable_thinking": false}`. Wins over `enable_thinking`. |
| `stop` | Optional list of strings that end the generation. None by default: the chat template ends the turn. |
| `presence_penalty`, `frequency_penalty`, `repeat_penalty` | Passed on every request, only when set: without them llama.cpp's defaults apply (0, 0 and 1.0). |

GPU support depends on how `llama-cpp-python` was built (CUDA, Vulkan, ROCm…). `ai install` detects
the GPU and offers the matching build: CUDA for NVIDIA, Vulkan for AMD and Intel; see
[Installation](09-installation.md#gpu-builds).

### ollama

`model_name` is the Ollama tag (e.g. `llama3.1:8b`); it's pulled if missing. The server is
`127.0.0.1` unless you set `"host"` in `model_properties` (e.g. `"host": "http://192.168.1.10:11434"`).

### causal_lm (Hugging Face Transformers)

`model_name` is the Hugging Face id (e.g. `google/gemma-4-E4B-it`). `quantization_bits` (`4` or
`8`, via bitsandbytes) reduces memory use; `0` = full precision.

### openai

| Setting | Property | Environment variable |
|---------|----------|----------------------|
| API key | — | `AI_API_KEY` |
| Base URL (for compatible servers: LM Studio, vLLM, OpenRouter…) | `base_url` | — |
| Azure | `azure_endpoint`, `api_version` | `AI_AZURE_ENDPOINT`, `AI_API_VERSION` |

### gemini

- API key: `GEMINI_API_KEY`.
- Vertex AI: `"vertex_ai": true` in `model_properties`, with Google Cloud credentials
  (`GOOGLE_APPLICATION_CREDENTIALS` or `gcloud auth application-default login`) and
  `GOOGLE_CLOUD_PROJECT`.

### jarvis (Brain Server)

Sends the request to a JARVIS Brain Server, which runs the model there.

```json
{
  "model_name": "default",
  "model_type": "jarvis",
  "model_properties": {
    "base_url": "http://gpu-box:9999",
    "server_model": "agents/gemma4-gguf",
    "n_ctx": 30000,
    "max_new_tokens": 12096,
    "temperature": 0.1
  }
}
```

- `base_url`: the server (or `AI_API_BASE_URL`; default `http://127.0.0.1:9999`).
- `server_model`: the **server's** model config to use (or `AI_SERVER_MODEL`).
- `n_ctx`: the remote model's window, so the local Context Sentinel can do its job.
- `fallback_model` (optional): a local model config (e.g. `"agents/gemma4-gguf"`) that answers
  while the server cannot be reached (connection refused, no route, connect timeout). Each call
  asks the server first; a busy server is waited for. Leave it out on a machine without a GPU.
  The history is cut to the local model's context, and a warning says it answered.

See [Server](07-server.md) for the server side and for relay mode, which does the same for a whole server.

### seq2seq_lm

Encoder-decoder models from Hugging Face (T5, FLAN-T5, BART), loaded by `T5Model`
(`core/llms/t5_model.py`). Uses the `transformers` engine, like `causal_lm`.

```json
{ "model_name": "google/flan-t5-base", "model_type": "seq2seq_lm",
  "model_properties": { "max_new_tokens": 256, "do_sample": false } }
```

The whole conversation is sent as one text ("System: … / User: … / Jarvis Ai: …") and the answer
comes back in one piece (no streaming). These models are good at short tasks such as translating
or summarising; they don't follow the agent format, so don't use them for agents.

### sd_cpp (image models)

See [Image models](#image-models) below.

## Image models

Configs with `"model_type": "sd_cpp"` are image models, not chat models: only the Brain Server runs
them, through `POST /api/v1/images/generations` and `ai image`. Two ship in `system/models/images/`,
both Apache 2.0 and sized for an 8 GB GPU:

| Config | Model | Steps | Notes |
|--------|-------|-------|-------|
| `images/z-image-turbo` (default) | Z-Image-Turbo 6B, Q4_K | 8 | Good at text in images. |
| `images/flux2-klein-4b` | FLUX.2 klein 4B, Q8_0 | 4 | Faster. |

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

- `files`: stable-diffusion-cpp-python's path arguments (`diffusion_model_path`, `llm_path`,
  `vae_path`, `clip_l_path`, `t5xxl_path`...). Each one is a local path or a Hugging Face file,
  downloaded into the HF cache the first time.
- `engine_options`: other `StableDiffusion` arguments (`offload_params_to_cpu`,
  `diffusion_flash_attn`, `keep_vae_on_cpu`, `flow_shift`...). An unknown key is refused.
- `defaults`: what a request leaves out (`width`, `height`, `steps`, `cfg_scale`,
  `sample_method`, `negative_prompt`, `vae_tiling`).
- `vae_tiling`: `"auto"` by default. The last stage (VAE decode) is what fills the GPU: about
  6.7 GB at 1024x1024, so the peak is ~7.7 GB on an 8 GB card. With `"auto"`, the worker decodes in
  tiles (a bit slower, far less memory) when the GPU has less free memory than
  `vae_tiling_min_free_mb` (default 7500), for example while a speech-to-text model holds part of
  it. `true` / `false` force it either way; a request may send its own value.

Optional keys: `loras` (`[{"repo_id", "filename", "strength"}]` or `{"path", "strength"}`, applied to
every image), `prompt_template` (`"pixel art sprite, {prompt}, game asset"`; a request with
`raw_prompt: true` skips it) and `ref_prompt_template` (used instead when the request sends
`ref_images`: base64 images the model uses as references, e.g. a character to keep consistent).

### Sprites

Two more image configs make pixel-art sprites, and `ai sprite` turns their output into real pixel art
on the client: k-centroid downscale to the art's pixel grid, a transparent background (flood fill from
each frame's border), a reduced palette, and an Aseprite-style JSON with the frames and animation
tags (Godot, Unity, Phaser... import it).

| Config | Model + LoRA | Output |
|--------|--------------|--------|
| `images/sprite-walk` | FLUX.2 klein base 4B + [pixel_spritesheet_4walk](https://huggingface.co/svntax-dev/pixel_spritesheet_4walk_small_lora_v1) (Apache 2.0) | 4x4 sheet of 32x32 frames: walk down/left/right/up (3 frames each), arms up, jump left/right, lying |
| `images/pixel-art` | FLUX.2 klein 4B + [pixel-art-lora](https://huggingface.co/Limbicnation/pixel-art-lora) (Apache 2.0) | one sprite (`--single`, `--pixels 64`) |

```bash
ai sprite "a knight in metal armor with a red plume"     # knight...png (128x128), .json, @4x.png, -raw.png
ai sprite "a witch" --ref witch.png --palette 16          # walk sheet of the character in an image
ai sprite "a slime monster" --single --pixels 64
ai sprite "a young warrior with a sword" --table          # side-view table: idle, run, attack, jump
ai sprite "a warrior" --table --actions idle,walk,attack,hurt,die --mirror --cell 160 --height 120
```

`--table` draws a side-view base character first (or uses `--ref`), then each frame of each action as
its own image, with the base as reference and a precise pose (4 per action: idle, walk, run, attack,
jump, hurt, die; ~6 s each on an RTX 4060). The frames are cut out, scaled so a standing pose is
`--height` pixels tall, put on a common ground line in `--cell`-sized cells, and share one palette
(32 colours by default). `--mirror` adds the rows facing left (`<action>_left` tags). It writes
`BASE.png`, `BASE.json`, `BASE@2x.png`, `BASE.gif` (every animation playing) and `BASE-raw/` (the base
and every generated frame).

**The LLM and the image model never share the GPU.** An image request unloads the chat model first.
If the chat model is busy, the request waits for it, or with `on_busy` refuses (`fail`) or cancels
the work (`force`). The next chat request unloads the image model again. The idle unloader and
`ai models unload` free either one.

The model runs in a child process (`ai.core.images.sd_worker`), with the server's Python, or the
one in `AI_SD_WORKER_PYTHON` (a separate venv with stable-diffusion-cpp-python). Stopping that process frees all of
its GPU memory, and a crash in the C++ code doesn't take the server down.

```bash
ai image "a red fox in the snow"                  # image-<time>.png, through the local server
ai image "a red fox" -o fox.png --size 768x1024 --seed 42 -n 2
ai image "a red fox" --model images/flux2-klein-4b --server http://server-x:9999
ai image --list
```

## When the model doesn't fit in the GPU

If loading a local model fails for lack of GPU memory, JARVIS doesn't just crash. It shows who's
using the GPU (other JARVIS instances from its process registry, other programs from `nvidia-smi`,
or on Windows the GPU performance counters for an AMD GPU) and offers choices, for example:

- use the JARVIS server that's already running (it may already have this model);
- ask that server to switch to this model when it's free, or right away (cancelling its work);
- load the model here, partly on the GPU (slower).

It never stops another program by itself.

## Adding a provider

1. Subclass `BaseModel` (`src/ai/core/llms/base_llm.py`) and implement `chat` (streaming and
   non-streaming), plus loading and cleanup.
2. Use `api_retry.py` (`RetryPolicy`, `call_with_retry`, `stream_with_retry`) for network calls and
   raise `LLMAPIError` on failures, so agents report them as API errors and the session can be
   retried.
3. Add a `ModelType` (`src/ai/entities/model_enums.py`) and a `_create_*` branch in
   `EngineManager.load_model_instance` (`src/ai/services/engine_manager.py`).
4. Add the engine and its dependencies to `scripts/install_engines.py`, and to the engine check in
   `EngineManager.is_engine_installed`.

---

## Code map

| File | Role |
|------|------|
| `core/llms/base_llm.py` | `BaseModel` and `ModelParams` (common properties). |
| `core/llms/gguf_model.py` | llama.cpp (text and vision). |
| `core/llms/ollama_model.py` | Ollama. |
| `core/llms/huggingface_model.py`, `core/llms/hf/` | Transformers. |
| `core/llms/open_ai.py` | OpenAI and compatible APIs. |
| `core/llms/gemini.py` | Gemini (API key and Vertex). |
| `core/llms/jarvis.py` | Client for a JARVIS Brain Server. |
| `core/llms/api_retry.py` | Retries and `LLMAPIError`. |
| `core/llms/load_errors.py` | `GpuMemoryError` and friends. |
| `services/engine_manager.py` | Engine check and model instantiation. |
| `services/model_orchestrator.py` | Finds configs (`user/` → `system/`) and loads the model. |
| `services/gpu_advisor.py` | Choices when a model doesn't fit. |
| `model_config_manager.py` | `ai models generate`. |
