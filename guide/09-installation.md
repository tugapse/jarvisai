# 9. Installation

- [Requirements](#requirements)
- [Linux](#linux)
- [Optional engines](#optional-engines)
- [GPU builds](#gpu-builds)
- [Windows](#windows)
- [Installing as a package](#installing-as-a-package)
- [Shell autocompletion](#shell-autocompletion)
- [Updating](#updating)
- [Troubleshooting](#troubleshooting)

---

## Requirements

- **Python 3.10–3.13**, with `venv`. It is developed and tested on 3.13; 3.10 is the minimum the code needs (`X | None` annotations, `str.removeprefix`).
- **Linux** is the main platform. Windows has build scripts and an executable, but gets less testing.
- Optional, depending on what you use:
  - a GPU for fast local models: NVIDIA (CUDA) for GGUF, Transformers and the voice; AMD or Intel
    (Vulkan) for GGUF;
  - a C/C++ toolchain and CMake only to build `llama-cpp-python` from source (the menu installs
    prebuilt CPU, CUDA and Vulkan builds);
  - Node.js (`npx`) for the shipped MCP servers;
  - PortAudio + libsndfile for the voice;
  - Ollama, or API keys for OpenAI / Gemini, if you use those.

## Linux

```bash
git clone https://github.com/tugapse/jarvisai.git ai
cd ai
./build.sh
```

What `build.sh` does:
1. creates `.venv` if it doesn't exist;
2. upgrades pip and installs `requirements.txt` (the base: `prompt_toolkit`, `requests`, `mcp`,
   `numpy`, `colorama`, …) via `scripts/dependency_installer.py`;
3. opens the **engine menu** (`scripts/install_engines.py`) so you pick what else to install.

Then:

```bash
./run.sh --version
./run.sh                       # first run creates ~/Ai (your AI folder)
```

`run.sh` activates `.venv`, sets `PYTHONPATH=src` and runs `src/ai/main.py` with your arguments.

## Optional engines

Everything heavy is optional. Open the menu any time with:

```bash
./run.sh install
```

Choosing an installed engine offers to uninstall it (shared dependencies are kept).
What's installed is recorded in `installed_engines.json` in the project folder, and JARVIS checks it
before loading a model or module.

| Engine | For | Main packages | System packages (Debian / Arch) |
|--------|-----|---------------|---------------------------------|
| Llama-CPP GGUF | `gguf` models | `llama-cpp-python`, `huggingface-hub` | Vulkan build: `libvulkan1 mesa-vulkan-drivers` / `vulkan-icd-loader vulkan-radeon`; source builds: `build-essential cmake` / `base-devel cmake` |
| Transformers (HF) | `causal_lm` models | `torch`, `transformers`, `accelerate`, `bitsandbytes`, … | — |
| Ollama (Local API) | `ollama` models | `ollama` | `curl` (and Ollama itself) |
| OpenAI (Cloud API) | `openai` models | `openai` | — |
| Gemini (API Key & Vertex AI) | `gemini` models | `google-genai`, `pillow` | — |
| Neural Hub (Main PC Server) | `ai server` | `fastapi`, `uvicorn`, `pydantic`, `python-multipart` | — |
| Neural Link (Tiny PC Client) | `jarvis` models (talk to a server) | `requests`, `pydantic` | — |
| Long Term Memory (ChromaDB) | Long-term memory, semantic knowledge search | `sentence-transformers`, `chromadb` | `sqlite3 libsqlite3-dev` / `sqlite` |
| Image generation (stable-diffusion.cpp) | Image models on the Brain Server ([Images](11-images.md#installing)) | `stable-diffusion-cpp-python` (built from source, patched for CUDA 13.x), `huggingface-hub`, `pillow` | `build-essential cmake nvidia-cuda-toolkit` / `base-devel cmake cuda` |
| Voice Module (Realtime TTS) | Voice | VibeVoice (from GitHub), `torch`, `soundfile`, `librosa`, `pyaudio` | `portaudio19-dev libsndfile1` / `portaudio libsndfile` |

The menu checks the system packages and prints the command for your distro when one is missing.

## GPU builds

When you install the GGUF engine, the menu lists the GPUs it finds (and what Vulkan and ROCm see)
and offers a `llama-cpp-python` build, recommending one:

| Option | When it is recommended | How it installs |
|--------|------------------------|-----------------|
| NVIDIA CUDA | an NVIDIA GPU | prebuilt wheel for the CUDA version read from `nvidia-smi` (13.x, 12.x…), or a source build |
| Vulkan | an AMD or Intel GPU that Vulkan sees | prebuilt wheel; needs only the GPU driver's Vulkan runtime |
| AMD ROCm / HIP | never (offered when ROCm is installed) | source build for the `gfx` targets `rocminfo` reports |
| CUDA or Vulkan from source | never | needs a C/C++ toolchain; Vulkan also needs the Vulkan SDK (`glslc`) |
| CPU only | no supported GPU | prebuilt CPU wheel |

Prebuilt builds are installed with `--only-binary`: if there is no wheel of the pinned version for
your platform, the install fails instead of quietly compiling a CPU-only engine. After installing,
the menu loads the engine and shows the GPU it uses (`GPU offload: on`). The build is recorded in
`installed_engines.json` (`"backend": "vulkan"`) and shown in the menu.

**AMD GPUs.** Vulkan is the simplest choice and the only one for GPUs ROCm doesn't support, such
as the integrated Radeon of Ryzen APUs. ROCm can be faster on the discrete GPUs it supports, but has
no prebuilt wheels.

**Integrated GPUs** share the system RAM, but llama.cpp can only use the memory the BIOS/UEFI reserves
for the GPU, even though Vulkan reports more as free. On Windows JARVIS reads that memory (for NVIDIA it
uses `nvidia-smi`) and loads fewer layers on the GPU when a model would leave too little free. On an
integrated GPU, generation speed is close to the CPU's (both share the memory bandwidth); the gain
is in reading long prompts.

To build by hand (inside `.venv`):

```bash
# NVIDIA / CUDA (Linux or Windows)
CMAKE_ARGS="-DGGML_CUDA=on -DGGML_CUDA_FORCE_CUBLAS=on -DLLAVA_BUILD=off -DCMAKE_CUDA_ARCHITECTURES=native" FORCE_CMAKE=1 \
  pip install llama-cpp-python --no-cache-dir --force-reinstall --upgrade
```

```powershell
# Vulkan, prebuilt (AMD, Intel or NVIDIA; Windows or Linux)
pip install "llama-cpp-python==0.3.36" --extra-index-url https://abetlen.github.io/llama-cpp-python/whl/vulkan --only-binary=llama-cpp-python --force-reinstall --no-cache-dir
# Vulkan from source (needs the Vulkan SDK)
$env:CMAKE_ARGS = "-DGGML_VULKAN=on"
pip install llama-cpp-python --no-cache-dir --force-reinstall --upgrade
```

```bash
# AMD ROCm / HIP from source (Linux; gfx1030 is an example: rocminfo lists yours)
HIPCXX="$(hipconfig -l)/clang" HIP_PATH="$(hipconfig -R)" CMAKE_ARGS="-DGGML_HIP=on -DGPU_TARGETS=gfx1030" FORCE_CMAKE=1 \
  pip install llama-cpp-python --no-cache-dir --force-reinstall --upgrade
```

The Transformers engine and the voice use PyTorch, which this menu installs for CUDA or the CPU only.

If a model doesn't fit in the GPU when loading, JARVIS offers alternatives instead of crashing
(see [Models](06-models.md#when-the-model-doesnt-fit-in-the-gpu)).

## Windows

```powershell
.\build.ps1           # same as build.sh: .venv, requirements, engine menu
.\run.ps1             # run from the checkout (run.cmd also works)
```

**Executable.** `compile.ps1` builds `dist\ai.exe`, which bundles `run.ps1`, the Python source, the
assets and the installer:

```powershell
.\compile.ps1
```

- `ai.exe` needs a `.venv` folder next to it: copy both together to run without the source checkout
  (e.g. `.\ai.exe -m "hello"`).
- `compile.ps1` uses the environment in `AI_VENV_PATH` if set (relative paths are resolved from the
  project folder); otherwise `.venv` in the project folder or its parent; otherwise `python` on
  `PATH`.
- `.\ai.exe install` adds engines; it updates `installed_engines.json` beside the EXE.

> On Windows `smart_search` searches file contents in Python when there's no `grep` on `PATH`, and
> desktop notifications fall back to the terminal bell when no notifier is available.

## Installing as a package

Each GitHub release is published to a package index on GitHub Pages
(`https://tugapse.github.io/python-index/`):

```bash
pip install --extra-index-url https://tugapse.github.io/python-index/ ai
ai --version
```

This installs the `ai` command (same as `./run.sh`). The engines are still installed with
`ai install`.

## Shell autocompletion

JARVIS ships tab-completion scripts for commands, sub-commands, flags, and local config names
(models, pipelines, tasks, and system prompts from `AI_ASSISTANT_DIRECTORY`, defaulting to `~/Ai`).

### Linux (Bash)

Requires the `bash-completion` package (already installed on most distributions; otherwise install
it via your package manager, e.g. `sudo apt install bash-completion`).

Add the following line to your `~/.bashrc`, replacing `/path/to/ai` with your JARVIS checkout or
installation folder:

```bash
source "/path/to/ai/assets/scripts/linux/autocomplete.bashrc"
```

Reload your shell (or open a new terminal):

```bash
source ~/.bashrc
```

You can now press `Tab` after `ai` to complete commands, actions, flags, and values (for example,
`ai kn<Tab>`, `ai knowledge <Tab>`, or `ai --model <Tab>`).

### Windows (PowerShell)

Add the following line to your PowerShell profile (`$PROFILE`), replacing `C:\path\to\ai` with your
JARVIS checkout or installation folder:

```powershell
. "C:\path\to\ai\assets\scripts\windows\autocomplete.ps1"
```

If your profile file does not exist yet, create it first:

```powershell
if (-not (Test-Path $PROFILE)) {
    New-Item -ItemType File -Path $PROFILE -Force | Out-Null
}
notepad $PROFILE
```

Reload your profile (or open a new PowerShell window):

```powershell
. $PROFILE
```

## Updating

```bash
git pull
./build.sh            # picks up new base requirements
```

Your AI folder isn't touched by an update. New versions of shipped templates (pipelines, prompts,
model configs in `system/`) are **not** copied over your existing ones; to get them, delete the
files you want refreshed from `~/Ai/system/` and run JARVIS again (see
[Configuration](08-configuration.md#how-templates-are-copied)).

## Troubleshooting

| Problem | Try |
|---------|-----|
| "The engine for X is not installed" | `./run.sh install` and pick that engine. |
| `llama-cpp-python` fails to build | Install the toolchain (`build-essential cmake` / `base-devel cmake`); for CUDA make sure `nvcc` matches the version you picked. |
| GGUF runs on the CPU only | It was built without GPU support: reinstall the GGUF engine and pick CUDA (NVIDIA) or Vulkan (AMD/Intel); the menu then shows `GPU offload: on`. Check `n_gpu_layers` is `-1`. |
| Vulkan build: no GPU / does not load | Update the GPU driver (it brings the Vulkan runtime); on Linux install `libvulkan1 mesa-vulkan-drivers` (`vulkan-icd-loader vulkan-radeon` on Arch). `vulkaninfo --summary` should list the GPU. |
| GGUF crashes on long prompts on an integrated GPU (Windows Error `0xe06d7363`) | The GPU ran out of its reserved memory: set `n_batch` (e.g. `256`) or fewer `n_gpu_layers` in the model config, or reserve more memory for the GPU in the BIOS/UEFI. |
| Out of GPU memory | Pick one of the alternatives JARVIS offers, lower `n_ctx`, use a smaller quantization, or use the running server. |
| `pyaudio` fails to install | Install PortAudio first (`portaudio19-dev` / `portaudio`). |
| JARVIS waits on stdin | Something left stdin open: pass the prompt with `-m`, or set `AI_STDIN_WAIT=0`. |
| MCP servers fail to start | They need Node.js (`npx`); GitHub also needs a token in `env`. `ai mcp disable NAME` turns one off. |
| Settings "reset" / templates missing | Check `AI_ASSISTANT_DIRECTORY` (default `~/Ai`). Don't use `ai config reset` unless you mean it: it resets `config.json`. |
| Something else | Run with `-pl` (logs) or `-pdb` (debug), or `-dc` to keep the screen from clearing. |
