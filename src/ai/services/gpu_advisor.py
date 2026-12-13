"""What to do when a local model does not fit in the free GPU memory.

When a load fails with GpuMemoryError, GpuAdvisor tells the user who holds the GPU (other JARVIS
instances from the process registry, other programs from nvidia-smi, or on Windows the GPU
performance counters for an AMD GPU) and offers what can be done:
use a running JARVIS server instead, ask it to switch model (when free, or now), or load the model
partly on the GPU. It never stops another program.
"""

import copy
import gc
import os
import subprocess
import sys
from dataclasses import dataclass, field
from typing import Callable, List, Optional

import ai.functions as func
from ai.color import Color
from ai.core.llms.load_errors import GpuMemoryError
from ai.services.local_server import client_config, model_key, same_model
from ai.services.process_manager import ProcessManager
from ai.services.locale_service import LocaleService


def _t(key: str, /, **kwargs: object) -> str:
    """
    Translates a localization key using the LocaleService.

    Args:
        key: The localization key string.
        **kwargs: Keyword arguments to pass to the translation function.

    Returns:
        The translated string.
    """
    return LocaleService.get_instance().get(f"services.gpu_advisor.{key}", **kwargs)


@dataclass
class GpuHolder:
    """
    Represents a process currently using GPU memory.

    Attributes:
        pid: The Process ID of the holder.
        name: The name of the process.
        used_mb: The amount of GPU memory used by the process in megabytes.
        instance: The registry entry of the process if it is a JARVIS instance, otherwise None.
    """
    pid: int
    name: str
    used_mb: int
    instance: Optional[dict] = None


@dataclass
class GpuSnapshot:
    """
    A snapshot of the current GPU memory state.

    Attributes:
        free_mb: The amount of free GPU memory in megabytes.
        total_mb: The total GPU memory in megabytes.
        holders: A list of GpuHolder objects currently using memory.
    """
    free_mb: int
    total_mb: int
    holders: List[GpuHolder] = field(default_factory=list)


@dataclass
class Choice:
    """
    Represents a selectable option for the user.

    Attributes:
        label: The display label for the choice.
        run: A callable function that executes the action associated with this choice.
    """
    label: str
    run: Callable[[], object]


def nvidia_snapshot(timeout: float = 5.0) -> Optional[GpuSnapshot]:
    """
    Queries the first NVIDIA GPU for its free/total memory and the processes using it.

    Args:
        timeout: The timeout in seconds for the nvidia-smi command.

    Returns:
        A GpuSnapshot object if successful, or None if nvidia-smi is unavailable or fails.
    """
    def query(args):
        """Helper function to execute nvidia-smi queries."""
        out = subprocess.run(["nvidia-smi", *args, "--format=csv,noheader,nounits"],
                             capture_output=True, text=True, timeout=timeout, stdin=subprocess.DEVNULL)
        if out.returncode != 0:
            raise OSError(out.stderr.strip())
        return [line.split(",") for line in out.stdout.strip().splitlines() if line.strip()]

    try:
        free, total = (int(v.strip()) for v in query(["--query-gpu=memory.free,memory.total"])[0][:2])
        holders = []
        for row in query(["--query-compute-apps=pid,process_name,used_memory"]):
            try:
                holders.append(GpuHolder(int(row[0]), os.path.basename(row[1].strip()), int(row[2].strip())))
            except (ValueError, IndexError):
                continue
        return GpuSnapshot(free, total, holders)
    except (OSError, ValueError, IndexError, subprocess.SubprocessError):
        return None


def nvidia_gpus(timeout: float = 3.0) -> List[dict]:
    """
    Retrieves detailed information for every NVIDIA GPU.

    Args:
        timeout: The timeout in seconds for the nvidia-smi command.

    Returns:
        A list of dictionaries, where each dictionary contains GPU metrics:
        {name, memory_used_mb, memory_total_mb, utilization_percent, temperature_c}.
        Returns an empty list if nvidia-smi is unavailable or fails.
    """
    fields = "name,memory.used,memory.total,utilization.gpu,temperature.gpu"
    try:
        out = subprocess.run(["nvidia-smi", f"--query-gpu={fields}", "--format=csv,noheader,nounits"],
                             capture_output=True, text=True, timeout=timeout, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError):
        return []
    if out.returncode != 0:
        return []

    def number(value: str) -> Optional[int]:
        """Safely converts a string value (potentially containing N/A) to an integer."""
        try:
            return int(float(value.strip()))
        except ValueError:
            return None  # "[N/A]" on some cards

    gpus = []
    for line in out.stdout.strip().splitlines():
        parts = line.split(",")
        if len(parts) < 5:
            continue
        gpus.append({
            "name": parts[0].strip(),
            "memory_used_mb": number(parts[1]),
            "memory_total_mb": number(parts[2]),
            "utilization_percent": number(parts[3]),
            "temperature_c": number(parts[4]),
        })
    return gpus


def amd_snapshot() -> Optional[GpuSnapshot]:
    """
    Queries the largest AMD GPU for its free/total memory and the processes using it.

    Note: This function is Windows-only. On Linux, it only checks VRAM, ignoring GTT memory.

    Returns:
        A GpuSnapshot object for the largest AMD GPU, or None if not on Windows or no AMD GPUs are found.
    """
    if sys.platform != "win32":
        return None
    from ai.services import amd_gpu
    found = amd_gpu.adapters()
    if not found:
        return None
    gpu = max(found, key=lambda a: a["total_mb"])
    holders = [GpuHolder(pid, name, used_mb) for pid, name, used_mb in amd_gpu.processes(gpu)]
    return GpuSnapshot(max(0, gpu["total_mb"] - gpu["used_mb"]), gpu["total_mb"], holders)


def gpu_snapshot() -> Optional[GpuSnapshot]:
    """
    Determines the appropriate GPU snapshot to use.

    It first attempts to use the NVIDIA snapshot; if that fails, it attempts the AMD snapshot.

    Returns:
        The GpuSnapshot from the first successful query, or None if both fail.
    """
    return nvidia_snapshot() or amd_snapshot()


def amd_gpus() -> List[dict]:
    """
    Retrieves detailed information for every AMD GPU.

    Returns:
        A list of dictionaries containing AMD GPU metrics. Returns an empty list if no AMD GPUs are found.
    """
    from ai.services import amd_gpu
    return [{
        "name": a["name"],
        "memory_used_mb": a["used_mb"],
        "memory_total_mb": a["total_mb"],
        "utilization_percent": a["utilization_percent"],
        "temperature_c": a["temperature_c"],
    } for a in amd_gpu.adapters()]


def local_gpus() -> List[dict]:
    """
    Aggregates GPU information from both NVIDIA and AMD GPUs on the local machine.

    Returns:
        A list containing all local GPU metrics from both vendors.
    """
    return nvidia_gpus() + amd_gpus()


def _gb(mb: int) -> str:
    """
    Converts a memory size from megabytes (MB) to gigabytes (GB) formatted to one decimal place.

    Args:
        mb: Memory size in megabytes.

    Returns:
        A formatted string representing the size in GB.
    """
    return f"{mb / 1024:.1f} GB"


class GpuAdvisor:
    """
    Resolves a GpuMemoryError by suggesting actions to allow model loading.

    This class analyzes GPU usage (via nvidia-smi or AMD tools) and offers choices
    to the user: use a remote server, load the model partially on the GPU, or attempt
    to find a better fit. It never forcibly terminates other processes.
    """

    PARTIAL_HEADROOM = 0.6  # share of the free memory given to layers (the rest: KV cache, buffers)

    def __init__(self, config_name: str, model_config: dict, system_prompt: str, tool_registry=None,
                 loader: Optional[Callable] = None, snapshot: Optional[Callable[[], Optional[GpuSnapshot]]] = None,
                 instances: Optional[Callable[[], List[dict]]] = None, interactive: Optional[bool] = None,
                 ask: Callable[[str], str] = input, find_config: Optional[Callable[[str], Optional[dict]]] = None,
                 auto_server: bool = True):
        """
        Initializes the GpuAdvisor with necessary context for GPU analysis and decision-making.

        Args:
            config_name: The model config that failed during loading (e.g., "default").
            model_config: The configuration dictionary of the model that failed to load.
            system_prompt: The system prompt associated with the model.
            tool_registry: A registry of tools available to the model.
            loader: A callable function used to build and load the model instance (defaults to EngineManager.load_model_instance).
            snapshot: A callable function that returns the current GPU state (defaults to gpu_snapshot).
            instances: A callable function that returns a list of running JARVIS instances (defaults to process registry).
            interactive: Boolean indicating if the user should be prompted for input (defaults to checking stdin/stdout).
            ask: The function used to read user input (defaults to input()).
            find_config: A callable to load alternative model configurations by key (defaults to internal finder).
            auto_server: If True, attempts to use an existing server instance if no terminal is present.
        """
        self.config_name = config_name
        self.key = model_key(config_name)
        self.model_config = model_config
        self.system_prompt = system_prompt
        self.tool_registry = tool_registry
        if loader is None:
            from ai.services.engine_manager import EngineManager
            loader = EngineManager.load_model_instance
        self.loader = loader
        self.snapshot = snapshot or gpu_snapshot
        self.instances = instances or self._registry_instances
        self.interactive = (sys.stdin.isatty() and sys.stdout.isatty()) if interactive is None else interactive
        self.ask = ask
        self.find_config = find_config or self._find_config
        self.auto_server = auto_server
        self._gpu_unusable = False  # set once a GPU load fails with an error other than out of memory

    # --- discovery -------------------------------------------------------------------------

    @staticmethod
    def _registry_instances() -> List[dict]:
        """
        Retrieves a list of all running JARVIS instances from the process directory.

        Returns:
            A list of dictionaries, each representing a running instance.
        """
        from ai.services.directory_manager import DirectoryManager
        return ProcessManager.list_instances(DirectoryManager().get_pid_directory())

    @staticmethod
    def _find_config(key: str) -> Optional[dict]:
        """
        Locates and loads a model configuration file based on a given key.

        Args:
            key: The unique identifier for the configuration to find.

        Returns:
            The loaded configuration dictionary, or None if not found or loading fails.
        """
        from ai.services.engine_manager import EngineManager
        from ai.services.model_orchestrator import ModelOrchestrator
        path = ModelOrchestrator.find_config_file(key)
        try:
            return EngineManager.load_config(path) if path else None
        except Exception:
            return None

    def _servers(self) -> List[dict]:
        """
        Filters the list of all running instances to return only those running as servers.

        Returns:
            A list of dictionaries representing active JARVIS server instances.
        """
        me = str(os.getpid())
        return [i for i in self.instances()
                if i.get("mode") == "server" and i.get("endpoint") and i.get("pid") != me]

    def _same_model(self, server_key: str) -> bool:
        """
        Checks if the model associated with a server key is the same as this instance's model.

        Args:
            server_key: The model key reported by the server.

        Returns:
            True if the models match, False otherwise.
        """
        return same_model(self.key, self.model_config, server_key, self.find_config)

    @staticmethod
    def _server_models(server: dict) -> List[str]:
        """
        Extracts and returns a list of all model keys loaded by a specific server instance.

        The models are returned ordered from largest to smallest.

        Args:
            server: The dictionary representing the server instance.

        Returns:
            A list of model keys (strings).
        """
        return [m.strip() for m in str(server.get("model") or "").split(",") if m.strip()]

    def _server_match(self, server: dict) -> Optional[str]:
        """
        Checks if this instance's model is currently loaded by the given server.

        Args:
            server: The dictionary representing the server instance.

        Returns:
            The model key if it matches, otherwise None.
        """
        return next((m for m in self._server_models(server) if self._same_model(m)), None)

    # --- actions ---------------------------------------------------------------------------

    def _via_server(self, server: dict, server_model: str, on_busy: Optional[str] = None):
        """
        Creates and returns a new model instance configured to communicate with a remote JARVIS server.

        Args:
            server: The dictionary representing the target server instance.
            server_model: The specific model key to use on the server.
            on_busy: Defines behavior if the server is busy ("wait" or "force").

        Returns:
            The newly loaded model instance.
        """
        config = client_config(server, server_model, self.model_config, on_busy=on_busy)
        func.log(f"Using the JARVIS server at {server['endpoint']} ({server_model}).")
        if on_busy == "wait" and not str(server.get("activity", "")).startswith("idle"):
            func.log(f"The server switches to {server_model} once its current work ends.")
        return self.loader(model_config=config, system_prompt=self.system_prompt, tool_registry=self.tool_registry)

    def _upper_bound(self, error: GpuMemoryError, free_mb: Optional[int]) -> int:
        """
        Calculates the theoretical maximum number of GPU layers that can fit, based on available memory.

        It estimates the layer size from the failed model's path and compares it against the free memory.

        Args:
            error: The GpuMemoryError that triggered this check.
            free_mb: The available free GPU memory in MB.

        Returns:
            The upper bound for the number of GPU layers to attempt loading.
        """
        blocks = self._block_count(error.model_path)
        requested = error.n_gpu_layers if isinstance(error.n_gpu_layers, int) and error.n_gpu_layers > 0 else None
        top = (blocks or requested or 32) - 1 if requested is None else requested - 1
        if blocks and free_mb is not None and error.model_path and os.path.isfile(error.model_path):
            per_layer_mb = os.path.getsize(error.model_path) / (1024 * 1024) / blocks
            if per_layer_mb > 0:
                top = min(top, int(free_mb / per_layer_mb))
        return max(0, top)

    @staticmethod
    def _block_count(model_path: str) -> Optional[int]:
        """
        Determines the number of layers in a GGUF model by reading its metadata without loading weights.

        Args:
            model_path: The file path to the GGUF model.

        Returns:
            The number of layers as an integer, or None if the file is invalid or metadata cannot be read.
        """
        if not model_path or not os.path.isfile(model_path):
            return None
        try:
            from llama_cpp import Llama
            meta = Llama(model_path=model_path, vocab_only=True, verbose=False).metadata or {}
            arch = meta.get("general.architecture", "")
            return int(meta[f"{arch}.block_count"])
        except Exception as e:
            func.debug(f"GpuAdvisor: cannot read the layer count of {model_path}: {e}")
            return None

    def load_partial(self, error: GpuMemoryError):
        """
        Attempts to load the model by finding the maximum number of layers that fit on the GPU,
        then loads it, without prompting the user.

        Args:
            error: The GpuMemoryError that occurred during the initial load attempt.

        Raises:
            GpuMemoryError: If even loading the model entirely on CPU fails.
        """
        snapshot = self.snapshot()
        return self._partial(error, snapshot.free_mb if snapshot else None)

    def _try_layers(self, layers: int):
        """
        Attempts to load the model with a specified number of layers offloaded to the GPU.

        Args:
            layers: The number of layers to offload to the GPU.

        Returns:
            The loaded model instance if successful, or None if a GpuMemoryError occurs.
        """
        if layers > 0 and self._gpu_unusable:
            return None
        config = copy.deepcopy(self.model_config)
        properties = config.setdefault("model_properties", {})
        properties["n_gpu_layers"] = layers
        if layers == 0:
            # Really CPU only: with a CUDA build, llama.cpp still puts the KV cache and the
            # compute buffer (which grows with n_ctx) on the GPU at 0 layers.
            properties.update(offload_kqv=False, op_offload=False)
        try:
            return self.loader(model_config=config, system_prompt=self.system_prompt,
                               tool_registry=self.tool_registry)
        except GpuMemoryError as e:
            func.debug(f"GpuAdvisor: {layers} GPU layers did not fit.")
            self._last_error = e.with_traceback(None)  # its frames hold the failed attempt alive
            del e
            gc.collect()
            return None
        except Exception as e:
            if layers == 0:
                raise
            func.out(_t("error.gpu_load_failed", YELLOW=Color.YELLOW, key=self.key, e=e, RESET=Color.RESET))
            self._gpu_unusable = True
            self._last_error = e.with_traceback(None)
            del e
            gc.collect()
            return None

    @staticmethod
    def _unload(llm) -> None:
        """
        Safely unloads a model instance if it possesses an 'unload' method.

        Args:
            llm: The model instance to unload.
        """
        unload = getattr(llm, "unload", None)
        if callable(unload):
            try:
                unload()
            except Exception as e:
                func.debug(f"GpuAdvisor: unload failed: {e}")
        gc.collect()

    def _partial(self, error: GpuMemoryError, free_mb: Optional[int]):
        """
        Performs a binary search to find the optimal number of GPU layers that fit the model,
        loading it partially if necessary, down to CPU-only.

        Args:
            error: The initial GpuMemoryError.
            free_mb: The available free GPU memory.

        Returns:
            The successfully loaded model instance.

        Raises:
            GpuMemoryError: If the model cannot be loaded even when running entirely on CPU.
        """
        self._last_error = error
        self._gpu_unusable = False
        func.out(_t("status.finding_gpu_fit", CYAN=Color.CYAN, key=self.key, RESET=Color.RESET))
        top = self._upper_bound(error, free_mb)
        llm = self._try_layers(top) if top > 0 else None
        best, best_layers = (llm, top) if llm is not None else (None, 0)
        lo, hi = 0, top - 1
        while llm is None and lo < hi:
            mid = (lo + hi + 1) // 2
            if best is not None:
                self._unload(best)  # a kept load would take the memory the bigger try needs
                best = None
            attempt = self._try_layers(mid)
            if attempt is not None:
                lo, best, best_layers = mid, attempt, mid
            else:
                hi = mid - 1
        layers = best_layers if best is not None else lo
        if best is None:
            best = self._try_layers(layers)
            if best is None and layers > 0:
                layers, best = 0, self._try_layers(0)
        if best is None:
            raise self._last_error
        where = _t("status.layers_on_cpu", layers=layers) if layers else _t("status.cpu_only")
        func.out(_t("status.model_loaded_partial", YELLOW=Color.YELLOW, key=self.key, where=where, RESET=Color.RESET))
        return best

    # --- decision --------------------------------------------------------------------------

    def _describe(self, snapshot: Optional[GpuSnapshot], servers: List[dict]) -> List[str]:
        """
        Generates a list of descriptive strings detailing the GPU state and current usage.

        Args:
            snapshot: The current GPU snapshot, or None.
            servers: The list of active JARVIS server instances.

        Returns:
            A list of strings describing the GPU situation and available servers.
        """
        lines = [_t("error.gpu_memory_low", YELLOW=Color.YELLOW, key=self.key, snapshot=(" " + _t("status.gpu_memory_info", snapshot=_gb(snapshot.free_mb), snapshot1=_gb(snapshot.total_mb))) if snapshot else ".", RESET=Color.RESET)]
        by_pid = {i.get("pid"): i for i in self.instances()}
        holders = snapshot.holders if snapshot else []
        for holder in holders:
            holder.instance = by_pid.get(str(holder.pid))
        # Skip ourselves (our failed load left a CUDA context) and tiny users like the compositor.
        shown = [h for h in holders if h.used_mb >= 64 and h.pid != os.getpid()]
        if shown or servers:
            lines.append(("      " + _t("status.gpu_holders_present")))
        for h in sorted(shown, key=lambda h: -h.used_mb):
            if h.instance:
                what = f"JARVIS {h.instance.get('mode', '?')}"
                if h.instance.get("model"):
                    what += f" ({h.instance['model']})"
                activity = f" - {h.instance['activity']}" if h.instance.get("activity") else ""
                lines.append(f"        • {what}  PID {h.pid}  {_gb(h.used_mb)}{activity}")
            else:
                lines.append(f"        • {h.name}  PID {h.pid}  {_gb(h.used_mb)}")
        listed = {str(h.pid) for h in shown}
        for s in servers:
            if s.get("pid") not in listed:
                lines.append(("        " + _t("status.server_in_use", s=s.get('model') or 'no model', s1=s.get('pid'), s2=s.get('activity', ''))))
        return lines

    def _choices(self, error: GpuMemoryError, snapshot: Optional[GpuSnapshot], servers: List[dict]) -> List[Choice]:
        """
        Generates the list of actionable choices presented to the user.

        Args:
            error: The GpuMemoryError that occurred.
            snapshot: The current GPU snapshot.
            servers: The list of active JARVIS server instances.

        Returns:
            A list of Choice objects representing available actions.
        """
        choices = []
        free_mb = snapshot.free_mb if snapshot else None
        for s in servers:
            loaded = self._server_models(s)
            current = loaded[0] if loaded else ""
            busy = not str(s.get("activity", "idle")).startswith("idle")
            match = self._server_match(s)
            if match:
                choices.append(Choice(_t("choice.use_server_same_model", current=match),
                                      lambda s=s, c=match: self._via_server(s, c)))
                continue
            if current:
                choices.append(Choice(_t("choice.use_server_any_model", current=current),
                                      lambda s=s, c=current: self._via_server(s, c)))
            when = _t("choice.server_busy_end") if busy else _t("choice.server_idle_now")
            choices.append(Choice(_t("choice.ask_server_switch", key=self.key, when=when),
                                  lambda s=s: self._via_server(s, self.key, on_busy="wait")))
            if busy:
                choices.append(Choice(_t("choice.force_server_switch", key=self.key),
                                      lambda s=s: self._via_server(s, self.key, on_busy="force")))
        choices.append(Choice(_t("choice.load_partial_gpu"), lambda: self._partial(error, free_mb)))
        return choices

    def resolve(self, error: GpuMemoryError):
        """
        The main resolution method. It describes the GPU state, presents choices, and executes the chosen action.

        If running without an interactive terminal, it automatically selects the best available option (server match or partial load).
        If interactive, it prompts the user to select an option.

        Args:
            error: The GpuMemoryError that needs resolution.

        Returns:
            The loaded model instance if successful, or None if the user cancels or all attempts fail.
        """
        snapshot = self.snapshot()
        servers = self._servers()
        for line in self._describe(snapshot, servers):
            func.out(line)
        choices = self._choices(error, snapshot, servers)

        if not self.interactive:
            same = [s for s in servers if self.auto_server and self._server_match(s)]
            labels = {_t("choice.use_server_same_model", current=self._server_match(s)) for s in same}
            pick = next((c for c in choices if c.label in labels), choices[-1]) if same else choices[-1]
            func.out(("      " + _t("status.no_terminal_prompt", pick=pick.label[0].lower() + pick.label[1:])))
            return self._run(pick)

        func.out(("      " + _t("question.what_to_do")))
        for n, choice in enumerate(choices, 1):
            func.out(f"        {n}) {choice.label}")
        func.out(("        " + _t("question.cancel_option", choices=len(choices) + 1)))
        while True:
            try:
                answer = self.ask((_t("prompt.choice_input") + " ")).strip() or "1"
            except (EOFError, KeyboardInterrupt):
                answer = str(len(choices) + 1)
            if answer.isdigit() and 1 <= int(answer) <= len(choices) + 1:
                break
            func.out(("      " + _t("warn.invalid_choice_input", choices=len(choices) + 1)))
        if int(answer) == len(choices) + 1:
            func.out(_t("status.cancelled"))
            return None
        return self._run(choices[int(answer) - 1])

    @staticmethod
    def _run(choice: Choice):
        """
        Executes the chosen action and handles potential loading errors.

        Args:
            choice: The Choice object selected by the user or automatically.

        Returns:
            The loaded model instance, or None if an error occurred during execution.
        """
        try:
            return choice.run()
        except GpuMemoryError as e:
            func.error(_t("error.cpu_only_failed", e=e))
        except Exception as e:
            func.error(_t("error.general_failure", e=e))
        return None