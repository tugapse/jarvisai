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
    "ollama": {
        "binary": "curl",
        "generic": "Curl",
        "debian": "curl",
        "arch": "curl"
    }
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
    {"id": "ollama", "name": "Ollama (Local API)", "deps": ["ollama", "requests"]},
    {"id": "openai", "name": "OpenAI (Cloud API)", "deps": ["openai"]},
    {"id": "gemini", "name": "Gemini (API Key & Vertex AI)", "deps": ["google-genai", "pillow"]},
    {"id": "server_hub", "name": "Neural Hub (Main PC Server)", "deps": ["fastapi", "uvicorn", "pydantic", "python-multipart"]},
    {"id": "client_link", "name": "Neural Link (Tiny PC Client)", "deps": ["requests", "pydantic"]},
    {"id": "vector_memory", "name": "Long Term Memory (ChromaDB)", "deps": ["sentence-transformers", "chromadb"]},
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

def update_engine_status(config, engine_id, is_installed):
    config[engine_id] = {"installed": is_installed}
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
        
        for i, eng in enumerate(ENGINES, 1):
            is_installed = config.get(eng['id'], {}).get("installed", False)
            status_text = f"{C_GREEN}[INSTALLED]{C_END}" if is_installed else f"{C_RED}[NOT INSTALLED]{C_END}"
            print(f"{C_BOLD}{i:2}. {eng['name']:<35}{C_END} {status_text}")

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
    env = os.environ.copy()
    deps = engine['deps']
    
    cmd = [venv_python, "-m", "pip", action]
    
    if action == "install":
        if not SystemDiagnostics.check_engine_deps(engine['id']):
            print(f"{C_RED}>>> Installation aborted.{C_END}")
            input("\nPress Enter to return to menu...")
            return

        if engine['id'] == "gguf":
            gpu = input(f"{C_CYAN}Enable CUDA (GPU) support for GGUF? (y/n): {C_END}").lower() == 'y'
            if gpu:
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
                if not cuda_choice:
                    cuda_choice = default_choice

                if cuda_choice == '1':
                    cmd += [
                        "--extra-index-url", "https://abetlen.github.io/llama-cpp-python/whl/cu130",
                        "--no-cache-dir", "--force-reinstall", "--upgrade"
                    ]
                elif cuda_choice == '2':
                    cmd += [
                        "--extra-index-url", "https://abetlen.github.io/llama-cpp-python/whl/cu124",
                        "--no-cache-dir", "--force-reinstall", "--upgrade"
                    ]
                elif cuda_choice == '3':
                    cmd += [
                        "--extra-index-url", "https://abetlen.github.io/llama-cpp-python/whl/cu114",
                        "--no-cache-dir", "--force-reinstall", "--upgrade"
                    ]
                else:
                    arch = input(f"{C_CYAN}Enter GPU architecture (e.g., 89 for RTX 4000) or press Enter for 'native': {C_END}").strip()
                    arch = arch if arch else "native"
                    env["CMAKE_ARGS"] = f"-DGGML_CUDA=on -DCMAKE_CUDA_ARCHITECTURES={arch}"
                    env["FORCE_CMAKE"] = "1"
                    cmd += ["--no-cache-dir", "--force-reinstall", "--upgrade"]
            else:
                cmd += ["--extra-index-url", "https://abetlen.github.io/llama-cpp-python/whl/cpu", "--upgrade"]
        elif engine['id'] == "voice_input":
            cmd += ["--extra-index-url", PYTHON_INDEX_URL, "--upgrade"]
        else:
            cmd += ["--upgrade"]
            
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
        update_engine_status(config, engine['id'], action == "install")
        print(f"\n{C_GREEN}>>> Success!{C_END}")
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