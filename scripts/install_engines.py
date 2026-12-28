import glob
import os
import sys
import subprocess
import json
import shutil
import re

C_BOLD = "\033[1m"
C_GREEN = "\033[92m"
C_RED = "\033[91m"
C_YELLOW = "\033[93m"
C_BLUE = "\033[94m"
C_CYAN = "\033[96m"
C_END = "\033[0m"

BASE_DIR = os.environ.get(
    "AI_PROJECT_ROOT",
    os.path.abspath(os.path.join(os.path.dirname(__file__), "..")),
)
CONFIG_FILE = os.environ.get(
    "AI_ENGINE_STATUS_FILE",
    os.path.join(BASE_DIR, "installed_engines.json"),
)
VENV_DIR = os.environ.get("AI_VENV_PATH", os.path.join(BASE_DIR, ".venv"))

# llama-cpp-python is pinned to a version known to work with this release.
# The 0.3.37 prebuilt CUDA wheels are compiled with AVX-512 and crash with
# "Illegal instruction" on CPUs without it (e.g. Intel 12th-14th gen).
LLAMA_CPP_VERSION = "0.3.36"

# Prebuilt llama-cpp-python wheels, one index per backend (cpu, vulkan, cu124, cu130...).
LLAMA_CPP_WHEELS = "https://abetlen.github.io/llama-cpp-python/whl"

# PCI vendor ids of the GPUs the GGUF menu knows how to accelerate.
GPU_VENDORS = {"10de": "nvidia", "1002": "amd", "8086": "intel"}

# llama.cpp builds the GGUF engine can install (the menu shows them in this order).
GGUF_BACKENDS = {
    "cuda": "NVIDIA CUDA (prebuilt)",
    "vulkan": "Vulkan (prebuilt: AMD, Intel, NVIDIA)",
    "rocm": "AMD ROCm / HIP (build from source)",
    "source": "CUDA or Vulkan, build from source (advanced)",
    "cpu": "CPU only",
}

# stable-diffusion-cpp-python (image generation): built from source; with CUDA when an NVIDIA GPU
# and nvcc are found. 0.4.7 is the first release tested with Z-Image and FLUX.2 klein.
SD_CPP_VERSION = "0.4.7"

# The user's package index (jarvis-wake, jarvis-stt). Extra index: everything else comes from PyPI.
PYTHON_INDEX_URL = "https://tugapse.github.io/python-index/"
STT_PIPX_LINE = (f'pipx install --pip-args="--extra-index-url {PYTHON_INDEX_URL}" "jarvis-stt[cuda]"'
                 "   (leave out [cuda] without an NVIDIA GPU)")

SYSTEM_REQS = {
    "gguf": {
        "binary": "gcc",
        "generic": "GCC, G++, CMake, Make",
        "debian": "build-essential cmake",
        "arch": "base-devel cmake"
    },
    "voice_engine": {
        "binary": "portaudio",
        "header": "/usr/include/portaudio.h",
        "generic": "PortAudio, libsndfile",
        "debian": "portaudio19-dev libsndfile1",
        "arch": "portaudio libsndfile"
    },
    "voice_input": {
        "binary": "portaudio",
        "header": "/usr/include/portaudio.h",
        "generic": "PortAudio",
        "debian": "libportaudio2",
        "arch": "portaudio"
    },
    "vector_memory": {
        "binary": "sqlite3",
        "generic": "SQLite3 Development Headers",
        "debian": "sqlite3 libsqlite3-dev",
        "arch": "sqlite"
    },
    "sd_cpp": {
        "binary": "cmake",
        "generic": "GCC, G++, CMake, Make (and the CUDA toolkit's nvcc for NVIDIA GPUs)",
        "debian": "build-essential cmake nvidia-cuda-toolkit",
        "arch": "base-devel cmake cuda"
    },
    "mesh3d": {
        "binary": "git",
        "generic": "Git, GCC/G++ and NVIDIA CUDA toolkit (nvcc) for Hunyuan3D texture extensions",
        "debian": "git build-essential nvidia-cuda-toolkit",
        "arch": "git base-devel cuda"
    },
    "ollama": {
        "binary": "curl",
        "generic": "Curl",
        "debian": "curl",
        "arch": "curl"
    },
    # GGUF engine, per build (checked once the build is chosen, see gguf_install_plan).
    "gguf_vulkan": {
        "generic": "the Vulkan loader and your GPU's Vulkan driver",
        "debian": "libvulkan1 mesa-vulkan-drivers",
        "arch": "vulkan-icd-loader vulkan-radeon (AMD) or vulkan-intel (Intel)",
        "windows": "the Vulkan runtime that comes with the GPU driver (update the AMD/Intel driver)",
    },
    "gguf_vulkan_source": {
        "generic": "a C/C++ toolchain, CMake and the Vulkan SDK (glslc)",
        "debian": "build-essential cmake libvulkan-dev glslc",
        "arch": "base-devel cmake vulkan-headers vulkan-icd-loader shaderc",
        "windows": "Visual Studio Build Tools (C++) and the Vulkan SDK (https://vulkan.lunarg.com)",
    },
    "gguf_rocm": {
        "generic": "ROCm with the HIP SDK (hipconfig)",
        "debian": "rocm-hip-sdk (from AMD's ROCm repository)",
        "arch": "rocm-hip-sdk",
        "windows": "the AMD HIP SDK, and a GPU it supports",
    },
}

class SystemDiagnostics:
    @staticmethod
    def get_distro():
        if os.path.exists("/etc/os-release"):
            with open("/etc/os-release") as f:
                content = f.read().lower()
                if "ubuntu" in content or "debian" in content:
                    return "debian"
                if "arch" in content:
                    return "arch"
        return "other"

    @staticmethod
    def detect_cuda_version():
        try:
            result = subprocess.run(["nvidia-smi"], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, check=True)
            for line in result.stdout.splitlines()[:3]:
                match = re.search(r"CUDA\s+(?:UMD\s+)?Version\s*:\s*([0-9]+\.[0-9]+)", line, re.IGNORECASE)
                if match:
                    return match.group(1)
        except Exception:
            pass
        return None

    @staticmethod
    def _run(args, timeout=30):
        """stdout of a command, "" when it is missing, fails or hangs."""
        try:
            out = subprocess.run(args, capture_output=True, text=True, errors="replace",
                                 timeout=timeout, stdin=subprocess.DEVNULL)
            return out.stdout if out.returncode == 0 else ""
        except (OSError, subprocess.SubprocessError):
            return ""

    @staticmethod
    def detect_gpus():
        """The display adapters as [{"vendor": "nvidia"|"amd"|"intel"|"other", "name": ...}]; [] when unknown."""
        if os.name == "nt":
            script = "Get-CimInstance Win32_VideoController | ForEach-Object { $_.PNPDeviceID + '|' + $_.Name }"
            lines = SystemDiagnostics._run(["powershell", "-NoProfile", "-NonInteractive", "-Command", script])
            gpus = []
            for line in lines.splitlines():
                pnp, _, name = line.partition("|")
                vendor = re.search(r"VEN_([0-9A-F]{4})", pnp, re.IGNORECASE)
                if vendor and name.strip():
                    gpus.append({"vendor": GPU_VENDORS.get(vendor.group(1).lower(), "other"), "name": name.strip()})
            return gpus
        if sys.platform.startswith("linux"):
            gpus, seen = [], set()
            # card0, card1... (card0-HDMI-A-1 and the like are connectors of the same device)
            for vendor_file in sorted(glob.glob("/sys/class/drm/card[0-9]*/device/vendor")):
                device_dir = os.path.realpath(os.path.dirname(vendor_file))
                if device_dir in seen:
                    continue
                seen.add(device_dir)
                try:
                    with open(vendor_file) as f:
                        vendor_id = f.read().strip().lower().replace("0x", "")
                    with open(os.path.join(device_dir, "device")) as f:
                        device_id = f.read().strip().lower().replace("0x", "")
                except OSError:
                    continue
                vendor = GPU_VENDORS.get(vendor_id, "other")
                gpus.append({"vendor": vendor, "name": f"{vendor.upper()} GPU [{vendor_id}:{device_id}]"})
            return gpus
        return []

    @staticmethod
    def has_vulkan_loader():
        """True when the Vulkan loader (vulkan-1.dll / libvulkan.so.1) the Vulkan build needs is installed."""
        if os.name == "nt":
            system32 = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32")
            return os.path.isfile(os.path.join(system32, "vulkan-1.dll"))
        import ctypes.util
        return ctypes.util.find_library("vulkan") is not None

    @staticmethod
    def vulkan_devices():
        """
        The GPUs Vulkan sees, from ``vulkaninfo --summary``, as [{"name", "type"}] (type: discrete,
        integrated...). Software renderers (llvmpipe) are left out. None without vulkaninfo.
        """
        if not shutil.which("vulkaninfo"):
            return None
        summary = SystemDiagnostics._run(["vulkaninfo", "--summary"])
        names = re.findall(r"deviceName\s*=\s*(.+)", summary)
        types = re.findall(r"deviceType\s*=\s*PHYSICAL_DEVICE_TYPE_(\w+)", summary)
        return [{"name": n.strip(), "type": t.lower().replace("_gpu", "")}
                for n, t in zip(names, types) if t != "CPU"]

    @staticmethod
    def has_rocm():
        """True when ROCm / the HIP SDK is installed (hipconfig, HIP_PATH or /opt/rocm)."""
        return bool(shutil.which("hipconfig") or os.environ.get("HIP_PATH") or os.path.isdir("/opt/rocm"))

    @staticmethod
    def rocm_gpu_targets():
        """The gfx targets ROCm reports for this machine's GPUs (e.g. ["gfx1030"]); [] when unknown."""
        for tool in ("rocminfo", "hipinfo"):
            if shutil.which(tool):
                found = re.findall(r"\bgfx[0-9a-f]{3,4}\b", SystemDiagnostics._run([tool]))
                if found:
                    return sorted(set(found))
        return []

    @staticmethod
    def has_msvc():
        """Windows: True when Visual Studio (Build Tools) has the C++ compiler a source build needs."""
        vswhere = os.path.join(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"),
                               "Microsoft Visual Studio", "Installer", "vswhere.exe")
        if not os.path.isfile(vswhere):
            return False
        return bool(SystemDiagnostics._run([vswhere, "-products", "*", "-requires",
                                            "Microsoft.VisualStudio.Component.VC.Tools.x86.x64",
                                            "-property", "installationPath"]).strip())

    @staticmethod
    def explain_requirement(req_key):
        """Prints the system packages ``SYSTEM_REQS[req_key]`` needs, for this OS / distro."""
        req = SYSTEM_REQS[req_key]
        if os.name == "nt":
            print(f"{C_YELLOW}Needs:{C_END} {C_BOLD}{req.get('windows', req['generic'])}{C_END}")
            return
        distro = SystemDiagnostics.get_distro()
        if distro == "debian":
            print(f"{C_YELLOW}Please run:{C_END} {C_BOLD}sudo apt update && sudo apt install {req['debian']}{C_END}")
        elif distro == "arch":
            print(f"{C_YELLOW}Please run:{C_END} {C_BOLD}sudo pacman -S {req['arch']}{C_END}")
        else:
            print(f"{C_YELLOW}Needs:{C_END} {C_BOLD}{req['generic']}{C_END}")

    @staticmethod
    def check_engine_deps(engine_id):
        req = SYSTEM_REQS.get(engine_id)
        if not req:
            return True

        binary_to_check = req["binary"]
        has_dep = shutil.which(binary_to_check) is not None

        if not has_dep and "header" in req:
            has_dep = os.path.exists(req["header"])

        if engine_id in ["gguf", "vector_memory"] and not has_dep:
            has_dep = bool(shutil.which("gcc") or shutil.which("g++"))

        if not has_dep:
            distro = SystemDiagnostics.get_distro()
            print(f"\n{C_RED}{C_BOLD}[!] SYSTEM DEPENDENCY MISSING: {engine_id.upper()}{C_END}")
            print(f"{C_CYAN}This engine requires system-level packages to compile or run.{C_END}")
            
            if distro == "debian":
                print(f"{C_YELLOW}Please run:{C_END} {C_BOLD}sudo apt update && sudo apt install {req['debian']}{C_END}")
            elif distro == "arch":
                print(f"{C_YELLOW}Please run:{C_END} {C_BOLD}sudo pacman -S {req['arch']}{C_END}")
            else:
                print(f"{C_YELLOW}Requirement Names:{C_END} {C_BOLD}{req['generic']}{C_END}")
                print("Please install these using your system's package manager.")
            
            choice = input(f"\n{C_BOLD}Proceed with pip install anyway? (y/n): {C_END}").lower()
            return choice == 'y'
        return True

ENGINES = [
    {"id": "gguf", "name": "Llama-CPP GGUF", "deps": [f"llama-cpp-python=={LLAMA_CPP_VERSION}", "huggingface-hub", "numpy"]},
    {"id": "transformers", "name": "Transformers (HF)", "deps": ["torch", "transformers", "accelerate", "huggingface-hub", "bitsandbytes", "autoawq", "turboquant", "gptqmodel"]},
    {"id": "ollama", "name": "Ollama (Local API)", "deps": ["ollama", "requests", "tqdm"]},
    {"id": "openai", "name": "OpenAI (Cloud API)", "deps": ["openai"]},
    {"id": "gemini", "name": "Gemini (API Key & Vertex AI)", "deps": ["google-genai", "pillow"]},
    {"id": "server_hub", "name": "Neural Hub (Main PC Server)", "deps": ["fastapi", "uvicorn", "pydantic", "python-multipart"]},
    {"id": "client_link", "name": "Neural Link (Tiny PC Client)", "deps": ["requests", "pydantic"]},
    {"id": "vector_memory", "name": "Long Term Memory (ChromaDB)", "deps": ["sentence-transformers", "chromadb"]},
    {"id": "sd_cpp", "name": "Image generation (stable-diffusion.cpp)", "deps": [f"stable-diffusion-cpp-python=={SD_CPP_VERSION}", "huggingface-hub", "pillow"]},
    {"id": "mesh3d", "name": "3D Mesh generation (Hunyuan3D)", "deps": []},
    {"id": "voice_input", "name": "Voice Input (wake word, ai voice)", "deps": ["jarvis-wake"]},
    {"id": "voice_engine", "name": "Voice Module (Realtime TTS)", "deps": ["huggingface-hub>=0.34.0,<1.0", "vibevoice[streamingtts] @ git+https://github.com/microsoft/VibeVoice.git", "torch", "transformers", "soundfile", "librosa", "einops", "pyaudio"]},
]

def setup_speech_to_text():
    """Voice input needs a jarvis-stt service. It has its own install (pipx): never in this venv."""
    print(f"\n{C_CYAN}Voice input sends what you say to a jarvis-stt service (speech to text).{C_END}")
    stt = shutil.which("jarvis-stt")
    if not stt:
        print(f"{C_YELLOW}jarvis-stt isn't installed. Install it on its own (not in JARVIS' venv):{C_END}")
        print(f"  {C_BOLD}{STT_PIPX_LINE}{C_END}")
        if sys.platform.startswith("linux"):
            print(f"  then {C_BOLD}jarvis-stt service install{C_END}   (systemd user service on port 8178)")
        else:
            print(f"  then run {C_BOLD}jarvis-stt serve{C_END} (port 8178)")
        print(f"Another machine? Set VOICE_INPUT_URL in config.json. Then: {C_BOLD}ai voice{C_END}")
        return
    if not sys.platform.startswith("linux"):
        print(f"Found {stt}. Start it with {C_BOLD}jarvis-stt serve{C_END}, then run {C_BOLD}ai voice{C_END}.")
        return
    answer = input(f"{C_BOLD}Found {stt}. Install (or refresh) its user service now? (y/n): {C_END}").lower()
    if answer == "y":
        subprocess.run([stt, "service", "install"])
    else:
        print(f"Later: {C_BOLD}jarvis-stt service install{C_END}, or run {C_BOLD}jarvis-stt serve{C_END} yourself.")
    print(f"Then: {C_BOLD}ai voice{C_END}")


# --- GGUF engine: which llama.cpp build -----------------------------------------------

def _confirm(prompt):
    return input(f"{C_BOLD}{prompt} (y/n): {C_END}").strip().lower() == "y"


def _wheel_args(index):
    """
    pip arguments for a prebuilt llama-cpp-python from one wheel index. --only-binary: without it,
    when the index lacks this version pip compiles the PyPI source without GPU flags, a CPU-only
    engine that looks installed. --force-reinstall: the same version from another index (switching
    from CPU to Vulkan, say) would otherwise count as already installed.
    """
    return ["--extra-index-url", f"{LLAMA_CPP_WHEELS}/{index}", "--only-binary=llama-cpp-python",
            "--no-cache-dir", "--force-reinstall", "--upgrade"]


# Source builds: never a cached wheel built with other CMAKE_ARGS.
SOURCE_ARGS = ["--no-binary=llama-cpp-python", "--no-cache-dir", "--force-reinstall", "--upgrade"]


def recommended_gguf_backend(gpus, vulkan_gpus):
    """
    The build the menu offers first: CUDA with an NVIDIA GPU; Vulkan with an AMD or Intel GPU
    unless Vulkan sees no GPU (``vulkan_gpus`` is [] without the loader, None when vulkaninfo is
    missing and the loader alone decides); else CPU.
    """
    vendors = {gpu["vendor"] for gpu in gpus}
    if "nvidia" in vendors:
        return "cuda"
    if vendors & {"amd", "intel"} and vulkan_gpus != []:
        return "vulkan"
    return "cpu"


def choose_gguf_backend():
    """Shows the GPUs found and asks which llama.cpp build to install. Returns a GGUF_BACKENDS key."""
    gpus = SystemDiagnostics.detect_gpus()
    vulkan_gpus = SystemDiagnostics.vulkan_devices() if SystemDiagnostics.has_vulkan_loader() else []
    default = recommended_gguf_backend(gpus, vulkan_gpus)

    print(f"\n{C_YELLOW}--- GPU acceleration for GGUF (llama.cpp) ---{C_END}")
    for gpu in gpus:
        print(f"{C_GREEN}[*]{C_END} {gpu['name']} ({gpu['vendor'].upper()})")
    if not gpus:
        print(f"{C_YELLOW}[!] Could not list this machine's GPUs.{C_END}")
    if vulkan_gpus is None:
        print("    Vulkan: loader found (install vulkaninfo / vulkan-tools to list its GPUs)")
    elif vulkan_gpus:
        print("    Vulkan: " + ", ".join(f"{d['name']} ({d['type']})" for d in vulkan_gpus))
    else:
        print(f"    Vulkan: {C_YELLOW}not available{C_END}")
    if SystemDiagnostics.has_rocm():
        print("    ROCm / HIP SDK: found")

    keys = list(GGUF_BACKENDS)
    print()
    for i, key in enumerate(keys, 1):
        mark = f" {C_GREEN}(recommended){C_END}" if key == default else ""
        print(f"{C_BOLD}{i}.{C_END} {GGUF_BACKENDS[key]}{mark}")
    while True:
        answer = input(f"\n{C_CYAN}Select option (1-{len(keys)}) [default {keys.index(default) + 1}]: {C_END}").strip()
        if not answer:
            return default
        if answer.isdigit() and 1 <= int(answer) <= len(keys):
            return keys[int(answer) - 1]
        print(f"{C_RED}Pick a number from the list.{C_END}")


def gguf_install_plan(backend, env):
    """
    How to install the chosen build. Source builds put their CMake flags in ``env``.

    Returns:
        (pip_args, backend, build): the backend actually built ("cuda", "vulkan", "rocm" or "cpu")
        and "wheel" or "source"; None when the user stops.
    """
    if backend == "cpu":
        return _wheel_args("cpu"), "cpu", "wheel"
    if backend == "vulkan":
        if not SystemDiagnostics.has_vulkan_loader():
            print(f"\n{C_RED}[!] The Vulkan loader is not installed: the Vulkan build would not start.{C_END}")
            SystemDiagnostics.explain_requirement("gguf_vulkan")
            if not _confirm("Install the Vulkan build anyway?"):
                return None
        return _wheel_args("vulkan"), "vulkan", "wheel"
    if backend == "cuda":
        return _cuda_plan(env)
    if backend == "rocm":
        return _rocm_plan(env)
    kind = input(f"{C_CYAN}Build with (1) CUDA or (2) Vulkan? [1]: {C_END}").strip()
    return _vulkan_source_plan(env) if kind == "2" else _cuda_source_plan(env)


def _cuda_plan(env):
    detected_cuda = SystemDiagnostics.detect_cuda_version()
    if detected_cuda:
        print(f"\n{C_GREEN}[*] Detected System CUDA Version via nvidia-smi: {detected_cuda}{C_END}")
    else:
        print(f"\n{C_YELLOW}[!] Could not automatically parse CUDA version from nvidia-smi.{C_END}")

    print(f"\n{C_YELLOW}--- Select CUDA Version ---{C_END}")
    print(f"{C_BOLD}1.{C_END} CUDA 13.x / Modern (cu130)")
    print(f"{C_BOLD}2.{C_END} CUDA 12.x (cu124)")
    print(f"{C_BOLD}3.{C_END} CUDA 11.4")
    print(f"{C_BOLD}4.{C_END} Build from Source (Advanced/Custom Hardware)")

    default_choice = "1" if detected_cuda and detected_cuda.startswith("13") else "2"
    cuda_choice = input(f"\n{C_CYAN}Select option (1/2/3/4) [default {default_choice}]: {C_END}").strip()
    cuda_choice = cuda_choice or default_choice
    indexes = {"1": "cu130", "2": "cu124", "3": "cu114"}
    if cuda_choice in indexes:
        return _wheel_args(indexes[cuda_choice]), "cuda", "wheel"
    return _cuda_source_plan(env)


def _source_toolchain_ok():
    """A source build needs a C/C++ compiler; when it is missing, asks whether to go on."""
    if os.name != "nt":
        return SystemDiagnostics.check_engine_deps("gguf")
    if SystemDiagnostics.has_msvc():
        return True
    print(f"\n{C_RED}[!] Visual Studio Build Tools with the C++ compiler were not found.{C_END}")
    print(f"Install 'Desktop development with C++' from {C_BOLD}https://visualstudio.microsoft.com/visual-cpp-build-tools/{C_END}")
    return _confirm("Build anyway?")


def _cuda_source_plan(env):
    if not _source_toolchain_ok():
        return None
    arch = input(f"{C_CYAN}Enter GPU architecture (e.g., 89 for RTX 4000) or press Enter for 'native': {C_END}").strip()
    env["CMAKE_ARGS"] = f"-DGGML_CUDA=on -DCMAKE_CUDA_ARCHITECTURES={arch or 'native'}"
    env["FORCE_CMAKE"] = "1"
    return SOURCE_ARGS, "cuda", "source"


def _vulkan_source_plan(env):
    if not _source_toolchain_ok():
        return None
    if not (os.environ.get("VULKAN_SDK") or shutil.which("glslc")):
        print(f"\n{C_RED}[!] The Vulkan SDK was not found (VULKAN_SDK / glslc): it compiles the GPU shaders.{C_END}")
        SystemDiagnostics.explain_requirement("gguf_vulkan_source")
        if not _confirm("Build anyway?"):
            return None
    env["CMAKE_ARGS"] = "-DGGML_VULKAN=on"
    env["FORCE_CMAKE"] = "1"
    return SOURCE_ARGS, "vulkan", "source"


def _rocm_plan(env):
    """ROCm has no prebuilt wheels: llama.cpp is built with HIP for the GPU targets given."""
    if not SystemDiagnostics.has_rocm():
        print(f"\n{C_RED}[!] ROCm / the HIP SDK was not found.{C_END}")
        SystemDiagnostics.explain_requirement("gguf_rocm")
        print(f"Without ROCm, the {C_BOLD}Vulkan{C_END} build also runs on AMD GPUs.")
        return None
    if os.name != "nt" and not _source_toolchain_ok():
        return None
    found = ",".join(SystemDiagnostics.rocm_gpu_targets())
    targets = input(f"{C_CYAN}GPU target(s), e.g. gfx1030 [{found or 'none found'}]: {C_END}").strip() or found
    if not targets:
        print(f"{C_RED}[!] A GPU target is needed (rocminfo lists it as gfx....).{C_END}")
        return None
    targets = targets.replace(",", ";")
    # GPU_TARGETS is llama.cpp's name for it; AMDGPU_TARGETS the one older releases read.
    cmake_args = f"-DGGML_HIP=on -DGPU_TARGETS={targets} -DAMDGPU_TARGETS={targets}"
    hipconfig = shutil.which("hipconfig")
    if os.name == "nt":
        # The HIP SDK's clang builds it, with Ninja (llama.cpp's Windows HIP instructions).
        hip_path = os.environ.get("HIP_PATH", "")
        env["PATH"] = os.path.join(hip_path, "bin") + os.pathsep + env.get("PATH", "")
        env["CMAKE_GENERATOR"] = "Ninja"
        cmake_args += " -DCMAKE_C_COMPILER=clang -DCMAKE_CXX_COMPILER=clang++"
    elif hipconfig:
        clang_dir = SystemDiagnostics._run([hipconfig, "-l"]).strip()
        rocm_path = SystemDiagnostics._run([hipconfig, "-R"]).strip()
        if clang_dir:
            env["HIPCXX"] = os.path.join(clang_dir, "clang")
        if rocm_path:
            env["HIP_PATH"] = rocm_path
    env["CMAKE_ARGS"] = cmake_args
    env["FORCE_CMAKE"] = "1"
    return SOURCE_ARGS, "rocm", "source"


# The ggml vendored by stable-diffusion-cpp-python 0.4.7 guards CCCL features wrongly and misses an
# include, so it does not build with CUDA 13.4+ (CCCL 3.5): fixed upstream in leejet/ggml edd2b43d.
_CCCL_GUARD = re.compile(
    r"#    if \(CCCL_MAJOR_VERSION >= 3 && CCCL_MINOR_VERSION >= (\d+)\)\n#        define (\w+)\n")


def patch_ggml_cccl(source_dir):
    """
    Applies the upstream CCCL fix to the vendored ggml CUDA sources under ``source_dir``: the version
    guard becomes ``major > 3 || (major == 3 && minor >= N)`` and ``<cuda/iterator>`` is included.
    Idempotent. Returns the patched files.
    """
    patched = []
    pattern = os.path.join(source_dir, "**", "ggml-cuda", "*.cu")
    for path in sorted(glob.glob(pattern, recursive=True)):
        with open(path, encoding="utf-8") as f:
            text = f.read()
        new = _CCCL_GUARD.sub(
            lambda m: (f"#    if (CCCL_MAJOR_VERSION > 3 || (CCCL_MAJOR_VERSION == 3 && CCCL_MINOR_VERSION >= {m.group(1)}))\n"
                       f"#        define {m.group(2)}\n#        include <cuda/iterator>\n"), text)
        if new != text:
            with open(path, "w", encoding="utf-8") as f:
                f.write(new)
            patched.append(path)
    return patched


def prepare_sd_cpp_source(venv_python, work_dir):
    """Downloads the stable-diffusion-cpp-python sdist from PyPI, unpacks it and patches it; returns its folder."""
    import tarfile
    import urllib.request
    meta_url = f"https://pypi.org/pypi/stable-diffusion-cpp-python/{SD_CPP_VERSION}/json"
    with urllib.request.urlopen(meta_url, timeout=60) as response:
        urls = json.load(response)["urls"]
    sdist = next(u for u in urls if u["packagetype"] == "sdist")
    archive = os.path.join(work_dir, sdist["filename"])
    print(f"{C_CYAN}>>> Downloading {sdist['filename']}...{C_END}")
    urllib.request.urlretrieve(sdist["url"], archive)
    with tarfile.open(archive) as tar:
        top = tar.getnames()[0].split("/")[0]
        tar.extractall(work_dir, filter="data")
    source = os.path.join(work_dir, top)
    patched = patch_ggml_cccl(source)
    print(f"{C_CYAN}>>> Patched {len(patched)} CUDA source(s) for current CUDA toolkits.{C_END}")
    return source


def cuda_architecture():
    """The first NVIDIA GPU's compute capability as CMake wants it ("89"), or None."""
    out = SystemDiagnostics._run(["nvidia-smi", "--query-gpu=compute_cap", "--format=csv,noheader"])
    first = out.strip().splitlines()[0].strip() if out.strip() else ""
    return first.replace(".", "") if re.fullmatch(r"\d+\.\d+", first) else None


def sd_cpp_install_plan(env):
    """
    pip arguments and backend for stable-diffusion-cpp-python, which always builds from source:
    CUDA (SD_CUDA=ON, only for this GPU's architecture, from the patched sdist) with an NVIDIA GPU
    and nvcc, otherwise CPU. None when the user gives up.
    """
    nvidia = any(g["vendor"] == "nvidia" for g in SystemDiagnostics.detect_gpus())
    nvcc = shutil.which("nvcc") or (os.path.isfile("/usr/local/cuda/bin/nvcc") and "/usr/local/cuda/bin/nvcc")
    args = ["--no-cache-dir", "--upgrade"]
    if nvidia and nvcc:
        arch = cuda_architecture()
        flags = " -DSD_CUDA=ON" + (f" -DCMAKE_CUDA_ARCHITECTURES={arch}" if arch else "")
        env["CMAKE_ARGS"] = (env.get("CMAKE_ARGS", "") + flags).strip()
        if "/usr/local/cuda/bin" in str(nvcc):
            env["CUDACXX"] = str(nvcc)
        print(f"{C_GREEN}>>> NVIDIA GPU and nvcc found: building stable-diffusion.cpp with CUDA.{C_END}")
        return args, "cuda"
    if nvidia:
        print(f"{C_YELLOW}[!] NVIDIA GPU found but no nvcc (CUDA toolkit): the build would be CPU only, "
              f"far too slow for images.{C_END}")
        SystemDiagnostics.explain_requirement("sd_cpp")
        if not _confirm("Install the CPU build anyway?"):
            return None
    return args, "cpu"


def verify_sd_cpp_engine(venv_python):
    """Imports the new stable-diffusion-cpp-python in the venv."""
    out = subprocess.run([venv_python, "-c", "import stable_diffusion_cpp; print('OK')"],
                         capture_output=True, text=True, errors="replace")
    if "OK" in out.stdout:
        print(f"{C_GREEN}>>> Image engine ready: try  ai image \"a red fox in the snow\"{C_END}")
    else:
        last = (out.stderr.strip().splitlines() or ["unknown error"])[-1]
        print(f"{C_RED}[!] stable-diffusion-cpp-python is installed but does not load: {last}{C_END}")


MESH3D_HOME = os.path.expanduser(os.environ.get("JARVIS_3D_HOME", "~/.local/share/jarvis-3d"))
MESH3D_REPOS = (
    ("Hunyuan3D-2", "https://github.com/Tencent/Hunyuan3D-2.git"),
    ("Hunyuan3D-2.1", "https://github.com/Tencent-Hunyuan/Hunyuan3D-2.1.git"),
)
MESH3D_DEPS = [
    "torch", "torchvision",
    "transformers>=4.46,<5", "diffusers>=0.32,<0.37",
    "accelerate", "safetensors", "huggingface-hub", "einops", "omegaconf",
    "opencv-python-headless", "pillow", "scipy", "scikit-image",
    "trimesh", "pymeshlab", "xatlas", "rembg", "onnxruntime",
]


def install_mesh3d_engine(config):
    """Installs Hunyuan3D in an isolated venv (~/.local/share/jarvis-3d) so its pins never clash with ai."""
    if not SystemDiagnostics.check_engine_deps("mesh3d"):
        print(f"{C_RED}>>> Installation aborted.{C_END}")
        input("\nPress Enter to return to menu...")
        return

    home = MESH3D_HOME
    venv_dir = os.path.join(home, ".venv")
    py = os.path.join(venv_dir, "Scripts", "python.exe") if os.name == "nt" else os.path.join(venv_dir, "bin", "python")

    try:
        os.makedirs(home, exist_ok=True)
        if not os.path.isfile(py):
            print(f"{C_BLUE}>>> Creating isolated 3D venv at {venv_dir}...{C_END}")
            subprocess.run([sys.executable, "-m", "venv", venv_dir], check=True)

        print(f"{C_BLUE}>>> Installing Hunyuan3D Python dependencies...{C_END}")
        subprocess.run([py, "-m", "pip", "install", "--upgrade", "pip", "wheel", "setuptools"], check=True)
        subprocess.run([py, "-m", "pip", "install", *MESH3D_DEPS], check=True)

        for folder, url in MESH3D_REPOS:
            dest = os.path.join(home, folder)
            if not os.path.isdir(dest):
                print(f"{C_BLUE}>>> Cloning {folder}...{C_END}")
                subprocess.run(["git", "clone", "--depth", "1", url, dest], check=True)

        hy2 = os.path.join(home, "Hunyuan3D-2")
        env = os.environ.copy()
        for cuda_candidate in ("/opt/cuda", "/usr/local/cuda"):
            if os.path.isdir(cuda_candidate):
                env.setdefault("CUDA_HOME", cuda_candidate)
                break
        for rel in ("hy3dgen/texgen/custom_rasterizer", "hy3dgen/texgen/differentiable_renderer"):
            ext_dir = os.path.join(hy2, rel)
            if os.path.isdir(ext_dir):
                print(f"{C_BLUE}>>> Building texture extension {rel}...{C_END}")
                subprocess.run([py, "-m", "pip", "install", "--no-build-isolation", "."], cwd=ext_dir, env=env, check=True)

        update_engine_status(config, "mesh3d", True, home=home)
        print(f"{C_GREEN}>>> 3D Mesh engine ready at {home}! Try: ai 3d --list{C_END}")
    except Exception as e:
        print(f"{C_RED}>>> Error installing 3D Mesh engine: {e}{C_END}")
    input("\nPress Enter to continue...")


def uninstall_mesh3d_engine(config):
    """Marks mesh3d uninstalled and optionally deletes the isolated 3D runtime directory."""
    home = config.get("mesh3d", {}).get("home") or MESH3D_HOME
    if os.path.isdir(home) and _confirm(f"Also delete isolated 3D runtime folder {home}?"):
        shutil.rmtree(home, ignore_errors=True)
    update_engine_status(config, "mesh3d", False)
    print(f"{C_GREEN}>>> 3D Mesh engine uninstalled.{C_END}")
    input("\nPress Enter to continue...")


def verify_gguf_engine(venv_python, backend):
    """Loads the new llama-cpp-python in the venv and tells whether it can use the GPU."""
    print(f"\n{C_BLUE}>>> Checking the GGUF engine...{C_END}")
    code = "import llama_cpp; print('GPU_OFFLOAD', llama_cpp.llama_supports_gpu_offload())"
    try:
        out = subprocess.run([venv_python, "-c", code], capture_output=True, text=True, errors="replace",
                             timeout=180, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError) as e:
        print(f"{C_YELLOW}[!] Could not check it: {e}{C_END}")
        return
    if out.returncode != 0:
        last = (out.stderr.strip().splitlines() or [f"exit code {out.returncode}"])[-1]
        print(f"{C_RED}[!] llama-cpp-python is installed but does not load: {last}{C_END}")
        print("If it stops with 'Illegal instruction', the wheel needs CPU features this CPU lacks: "
              "build from source (option 4).")
        return
    # ggml_vulkan: 0 = AMD Radeon ... | uma: 1 | ...   /   Device 0: NVIDIA GeForce ..., compute capability
    devices = [line.strip() for line in out.stderr.splitlines()
               if re.match(r"\s*(ggml_vulkan: \d+ =|Device \d+:)", line)]
    for device in devices:
        print(f"{C_GREEN}[*] {device}{C_END}")
    if backend == "cpu":
        print("CPU build: models run on the CPU.")
    elif "GPU_OFFLOAD True" in out.stdout:
        print(f"{C_GREEN}GPU offload: on.{C_END} Models with n_gpu_layers -1 load on the GPU.")
        if any("uma: 1" in device for device in devices):
            print(f"{C_YELLOW}Integrated GPU:{C_END} it can only use the memory reserved for it (set in the "
                  "BIOS/UEFI). JARVIS loads fewer layers on it when a model does not fit.")
    else:
        print(f"{C_YELLOW}[!] This build cannot use the GPU: models will run on the CPU.{C_END}")


def setup_venv():
    if not os.path.exists(VENV_DIR):
        print(f"{C_YELLOW}>>> .venv not found. Creating virtual environment...{C_END}")
        subprocess.run([sys.executable, "-m", "venv", VENV_DIR], check=True)
    
    if os.name == "nt":
        return os.path.join(VENV_DIR, "Scripts", "python.exe")
    return os.path.join(VENV_DIR, "bin", "python")

def load_config():
    if os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE, "r") as f:
                config = json.load(f)
                # Auto-migrate legacy gemini_api / gemini_vertex status if "gemini" isn't set yet
                if "gemini" not in config:
                    legacy_installed = (
                        config.get("gemini_api", {}).get("installed", False) or
                        config.get("gemini_vertex", {}).get("installed", False)
                    )
                    if legacy_installed:
                        config["gemini"] = {"installed": True}
                return config
        except Exception:
            return {}
    return {}

def save_config(config):
    with open(CONFIG_FILE, "w") as f:
        json.dump(config, f, indent=4)

def update_engine_status(config, engine_id, is_installed, **details):
    """Records an install (with ``details`` such as the GGUF backend) or an uninstall."""
    config[engine_id] = {"installed": is_installed, **(details if is_installed else {})}
    # Keep legacy keys synced in installed_engines.json so existing loaders never break
    if engine_id == "gemini":
        config["gemini_api"] = {"installed": is_installed}
        config["gemini_vertex"] = {"installed": is_installed}
    save_config(config)

def clear_screen():
    os.system('cls' if os.name == 'nt' else 'clear')

def main_menu():
    venv_python = setup_venv()
    
    while True:
        config = load_config()
        clear_screen()
        print(f"{C_CYAN}{C_BOLD}==============================================")
        print("      JARVIS AI ENGINE MANAGER & INSTALLER       ")
        print(f"=============================================={C_END}\n")
        
        name_width = max(len(e['name']) for e in ENGINES) + 2
        for i, eng in enumerate(ENGINES, 1):
            state = config.get(eng['id'], {})
            backend = f": {state['backend'].upper()}" if state.get("backend") else ""
            status_text = f"{C_GREEN}[INSTALLED{backend}]{C_END}" if state.get("installed") else f"{C_RED}[NOT INSTALLED]{C_END}"
            print(f"{C_BOLD}{i:2}. {eng['name']:<{name_width}}{C_END} {status_text}")

        print(f"\n{C_CYAN}----------------------------------------------{C_END}")
        print(f"{C_BOLD}[q] Quit{C_END}")
        print(f"{C_CYAN}----------------------------------------------{C_END}")
        
        choice = input(f"\n{C_BOLD}Select engine number (or 'q' to quit):{C_END} ").lower().strip()
        
        if choice == 'q': 
            break
        elif choice.isdigit():
            idx = int(choice) - 1
            if 0 <= idx < len(ENGINES):
                engine = ENGINES[idx]
                is_installed = config.get(engine['id'], {}).get("installed", False)
                action = "uninstall" if is_installed else "install"
                run_pip(engine, config, venv_python, action)

def run_pip(engine, config, venv_python, action):
    if engine["id"] == "mesh3d":
        if action == "install":
            install_mesh3d_engine(config)
        else:
            uninstall_mesh3d_engine(config)
        return

    env = os.environ.copy()
    deps = engine['deps']
    details = {}  # recorded with the install in installed_engines.json (GGUF: its backend)

    cmd = [venv_python, "-m", "pip", action]
    
    if action == "install":
        # The GGUF engine checks its system packages once its build is chosen (a prebuilt wheel
        # needs no compiler).
        if engine['id'] != "gguf" and not SystemDiagnostics.check_engine_deps(engine['id']):
            print(f"{C_RED}>>> Installation aborted.{C_END}")
            input("\nPress Enter to return to menu...")
            return

        if engine['id'] == "gguf":
            plan = gguf_install_plan(choose_gguf_backend(), env)
            if plan is None:
                print(f"{C_RED}>>> Installation aborted.{C_END}")
                input("\nPress Enter to return to menu...")
                return
            pip_args, backend, build = plan
            cmd += pip_args
            details = {"backend": backend, "build": build}
        elif engine['id'] == "voice_input":
            cmd += ["--extra-index-url", PYTHON_INDEX_URL, "--upgrade"]
        elif engine['id'] == "sd_cpp":
            plan = sd_cpp_install_plan(env)
            if plan is None:
                print(f"{C_RED}>>> Installation aborted.{C_END}")
                input("\nPress Enter to return to menu...")
                return
            cmd += plan[0]
            details = {"backend": plan[1]}
        else:
            cmd += ["--upgrade"]
            
        if engine['id'] == "sd_cpp" and details.get("backend") == "cuda":
            import tempfile
            source = prepare_sd_cpp_source(venv_python, tempfile.mkdtemp(prefix="sd-cpp-"))
            deps = [source if d.startswith("stable-diffusion-cpp-python") else d for d in deps]
            print(f"{C_YELLOW}>>> Building stable-diffusion.cpp with CUDA: this takes several minutes.{C_END}")

        cmd += deps

        if engine['id'] == "server_hub":
            print(f"{C_YELLOW}>>> Installing Brain Server (FastAPI). Ensure a LLM ENGINE is also installed.{C_END}")
        
        if engine['id'] == "client_link":
            print(f"{C_CYAN}>>> Installing Neural Link (Requests). Connect via --remote [URL].{C_END}")

        if engine['id'] == "voice_engine":
            print(f"{C_YELLOW}>>> Note: VibeVoice-Realtime requires CUDA for optimal performance.{C_END}")

    else:
        current_config = load_config()
        other_deps = set()
        for e in ENGINES:
            if e['id'] != engine['id'] and current_config.get(e['id'], {}).get("installed"):
                other_deps.update(re.split(r'[><=@\[]', d)[0].strip() for d in e['deps'])
        
        to_remove = [
            re.split(r'[><=@\[]', d)[0].strip()
            for d in deps
            if re.split(r'[><=@\[]', d)[0].strip() not in other_deps
        ]
        if not to_remove:
            update_engine_status(config, engine['id'], False)
            print(f"{C_YELLOW}>>> Dependencies shared. Registry updated without uninstallation.{C_END}")
            input("\nPress Enter to continue...")
            return
        cmd = [venv_python, "-m", "pip", "uninstall", "-y"] + to_remove

    try:
        print(f"\n{C_BLUE}>>> Executing {action} for {engine['name']}...{C_END}")
        subprocess.run(cmd, env=env, check=True)
        update_engine_status(config, engine['id'], action == "install", **details)
        print(f"\n{C_GREEN}>>> Success!{C_END}")
        if engine['id'] == "gguf" and action == "install":
            verify_gguf_engine(venv_python, details["backend"])
        if engine['id'] == "sd_cpp" and action == "install":
            verify_sd_cpp_engine(venv_python)
        if engine['id'] == "voice_input" and action == "install":
            setup_speech_to_text()
    except Exception as e:
        print(f"\n{C_RED}>>> Error: {e}{C_END}")
    input("\nPress Enter to continue...")

if __name__ == "__main__":
    try:
        main_menu()
    except KeyboardInterrupt:
        print(f"\n{C_YELLOW}Exiting Engine Manager...{C_END}")
    finally:
        sys.exit(0)