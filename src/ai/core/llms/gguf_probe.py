"""
A test load of a GGUF model in a child process, for llama.cpp GPU backends that cannot recover from
a failed load in the same process.

On Vulkan, a load whose GPU memory runs out when the context is created (``vk::Queue::submit:
ErrorOutOfDeviceMemory``, typical of integrated GPUs, which let more memory be reserved than they
have) leaves the device broken for the rest of the process: every later load that uses the GPU
fails with an access violation, so the search for the layers that fit (GpuAdvisor) never finds any.
GGUFImageLLM therefore loads the model in a child process first, with the same settings, evaluates
one batch of tokens there (Vulkan allocates part of its memory only on the first evaluation), and
makes the load in its own process only when both fitted. The result is cached by the model settings
and the free GPU memory: a load that fitted is not tested again while as much memory is free, and
one that did not fit is not tried again while no more memory is free.

``AI_GGUF_GPU_PROBE=0`` turns the test off, ``=1`` turns it on for every GPU backend (default: on
Vulkan builds of llama.cpp only).

Run as a script, this file is the child. It reads one JSON line (model path, n_ctx, the Llama
arguments), loads the model, evaluates one batch and writes one JSON line: ``{"status": "loaded"}``
(then keeps the model until a line arrives on stdin, while the parent reads the free GPU memory),
``{"status": "failed", "error": ...}`` (the load failed) or ``{"status": "eval_failed", ...}``.
llama.cpp's log goes to stderr. It imports only the standard library and llama_cpp.
"""
import collections
import functools
import hashlib
import json
import os
import subprocess
import sys
import threading
import time
from dataclasses import dataclass
from typing import Callable, Optional

FITS, NO_FIT, FAILED, UNKNOWN = "fits", "no_fit", "failed", "unknown"
PROBE_ENV = "AI_GGUF_GPU_PROBE"
PROBE_TIMEOUT = 600.0  # a big model read from a cold disk takes minutes
CACHE_LIMIT = 64
PROBE_VERSION = 1  # part of the cache key: a change to what the test checks drops older results


@dataclass
class ProbeResult:
    """What the test load found: FITS, NO_FIT, FAILED (not a memory problem) or UNKNOWN (no test)."""
    status: str
    reason: str = ""
    log_tail: str = ""
    cached: bool = False


@functools.lru_cache(maxsize=1)
def is_vulkan_build() -> bool:
    """True when the installed llama_cpp ships the Vulkan backend (ggml-vulkan.dll / libggml-vulkan.so)."""
    try:
        import importlib.util
        spec = importlib.util.find_spec("llama_cpp")
        if spec is None or not spec.origin:
            return False
        names = os.listdir(os.path.join(os.path.dirname(spec.origin), "lib"))
    except (ImportError, OSError, ValueError):
        return False
    return any("ggml-vulkan" in name.lower() for name in names)


def uses_gpu(load_kwargs: dict) -> bool:
    """False only for a load that keeps everything on the CPU (no layers, no KV cache or ops offloaded)."""
    return (load_kwargs.get("n_gpu_layers", 0) != 0 or load_kwargs.get("offload_kqv", True) is not False
            or load_kwargs.get("op_offload", True) is not False)


def needs_probe(model_path: str, load_kwargs: dict) -> bool:
    """Whether this load is tested in a child process first (see the module docstring)."""
    setting = os.environ.get(PROBE_ENV, "").strip().lower()
    if setting in ("0", "false", "no", "off"):
        return False
    if getattr(sys, "frozen", False) or not model_path or not os.path.isfile(model_path):
        return False  # no Python to start the child with / the real load reports the missing file
    if not uses_gpu(load_kwargs):
        return False
    return setting in ("1", "true", "yes", "on") or is_vulkan_build()


def check_fit(model_path: str, n_ctx: int, load_kwargs: dict, headroom_mb: int,
              snapshot: Callable[[], object], is_oom: Callable[[str], bool],
              cache_path: Optional[str] = None, run: Optional[Callable] = None,
              timeout: float = PROBE_TIMEOUT) -> ProbeResult:
    """
    Loads the model in a child process with these settings and tells whether it fits.

    Args:
        model_path: Path to the GGUF model file.
        n_ctx: The context size for the model.
        load_kwargs: Dictionary of arguments passed to the Llama loader.
        headroom_mb: Free GPU memory the load must leave (0: not checked), as _check_gpu_headroom.
        snapshot: Reads the GPU memory (an object with ``free_mb``, or None when it cannot).
        is_oom: Tells a GPU allocation failure from the engine log and error.
        cache_path: JSON file of earlier results (None: no cache).
        run: Runs the child (tests); default _run_child.
        timeout: Maximum time to wait for the child process to respond.
    """
    kwargs = {k: v for k, v in load_kwargs.items() if _jsonable(v)}
    request = {"model_path": model_path, "n_ctx": n_ctx, "kwargs": kwargs}
    key = _cache_key(model_path, n_ctx, kwargs, headroom_mb)
    free_before = _free_mb(snapshot)
    hit = _cache_lookup(cache_path, key, free_before)
    if hit is not None:
        return hit

    child = (run if run is not None else _run_child)(request, timeout, lambda: _free_mb(snapshot))
    status, log = child.get("status"), child.get("log", "")
    if status == "loaded":
        free = child.get("free_mb")
        if headroom_mb > 0 and kwargs.get("n_gpu_layers", 0) != 0 and free is not None and free < headroom_mb:
            result = ProbeResult(NO_FIT, f"the load leaves only {free} MB of GPU memory free "
                                         f"({headroom_mb} MB needed to generate)", log)
        else:
            result = ProbeResult(FITS, log_tail=log)
    elif status == "failed":
        error = child.get("error", "")
        result = ProbeResult(NO_FIT if is_oom(f"{log}\n{error}") else FAILED, error, log)
    elif status == "eval_failed":  # the file loads: what failed is the GPU memory the evaluation needs
        result = ProbeResult(NO_FIT, f"the model loaded but its first evaluation failed: {child.get('error', '')}", log)
    elif status == "crashed":
        result = ProbeResult(NO_FIT, f"the test load crashed (exit code {child.get('code')})", log)
    else:  # timeout / the child could not start: load in this process as before
        return ProbeResult(UNKNOWN, child.get("error", status or ""), log)

    if result.status in (FITS, NO_FIT):
        _cache_store(cache_path, key, result.status == FITS, free_before)
    return result


# --- the child process -------------------------------------------------------------------------

def _run_child(request: dict, timeout: float, read_free_mb: Callable[[], Optional[int]]) -> dict:
    """
    Starts this file as the child, sends ``request`` and reads its answer.

    Returns:
        A dictionary containing the status of the child process, engine log tail, and memory information.
    """
    flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
    try:
        proc = subprocess.Popen([sys.executable, "-u", os.path.abspath(__file__)], stdin=subprocess.PIPE,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8",
                                errors="replace", creationflags=flags)
    except OSError as e:
        return {"status": "unavailable", "error": str(e)}

    log = collections.deque(maxlen=60)
    drain = threading.Thread(target=lambda: [log.append(line) for line in proc.stderr], daemon=True)
    drain.start()
    answer = {}

    def read_reply():
        for line in proc.stdout:  # skips anything else the engine may print on stdout
            try:
                message = json.loads(line)
            except ValueError:
                continue
            if isinstance(message, dict) and "status" in message:
                answer["reply"] = message
                return

    reader = threading.Thread(target=read_reply, daemon=True)
    try:
        proc.stdin.write(json.dumps(request) + "\n")
        proc.stdin.flush()
        reader.start()
        reader.join(timeout)
        if reader.is_alive():
            proc.kill()
            return {"status": "timeout", "error": f"no answer in {int(timeout)} s"}
        reply = answer.get("reply")
        if reply is None:  # stdout closed without an answer: the child died
            code = proc.wait(timeout=30)
            drain.join(5)
            return {"status": "crashed", "code": code, "log": "".join(log)}
        if reply.get("status") == "loaded":
            reply["free_mb"] = read_free_mb()
        return {**reply, "log": "".join(log)}
    except (OSError, ValueError, subprocess.SubprocessError) as e:
        return {"status": "unavailable", "error": str(e), "log": "".join(log)}
    finally:
        try:
            proc.stdin.close()  # the child exits; its GPU memory is free once it is gone
            proc.wait(timeout=30)
        except (OSError, ValueError, subprocess.SubprocessError):
            proc.kill()
            proc.wait()


def _child_main() -> None:
    """
    The child process entry point. Reads a request from stdin, loads the model using llama_cpp,
    evaluates one batch, and writes a status message to stdout.
    """
    here = os.path.dirname(os.path.abspath(__file__))
    # This folder holds engine modules (open_ai.py, hf/...): keep them from shadowing real packages.
    sys.path[:] = [p for p in sys.path if os.path.abspath(p or os.curdir) != here]

    def reply(message: dict) -> None:
        sys.stdout.write(json.dumps(message) + "\n")
        sys.stdout.flush()

    request = json.loads(sys.stdin.readline())
    import ctypes
    from llama_cpp import Llama, llama_log_set

    def engine_log(level, message, user_data):
        try:
            if message:
                sys.stderr.write(message.decode("utf-8", "replace"))
        except Exception:
            pass

    callback = ctypes.CFUNCTYPE(None, ctypes.c_int, ctypes.c_char_p, ctypes.c_void_p)(engine_log)
    llama_log_set(callback, ctypes.c_void_p())
    try:
        model = Llama(model_path=request["model_path"], n_ctx=request["n_ctx"], verbose=False,
                      **request.get("kwargs", {}))
    except Exception as e:
        reply({"status": "failed", "error": f"{type(e).__name__}: {e}"})
    else:
        try:
            _warm_up(model, request["n_ctx"])
        except Exception as e:
            reply({"status": "eval_failed", "error": f"{type(e).__name__}: {e}"})
        else:
            reply({"status": "loaded"})
            sys.stdin.readline()  # the parent reads the free GPU memory meanwhile
    sys.stderr.flush()
    os._exit(0)  # skip interpreter teardown: llama_cpp can crash while it shuts down


def _warm_up(model, n_ctx: int) -> None:
    """
    Evaluates one full batch of tokens. Vulkan allocates part of its GPU memory only on the first
    evaluation: on an integrated GPU a load can fit and that first evaluation still run out (and
    abort the process), and the free memory read after the load does not tell the two apart.
    """
    size = max(1, min(int(getattr(model, "n_batch", 512) or 512), n_ctx - 1))
    tokens = model.tokenize(b" The quick brown fox jumps over the lazy dog.", add_bos=True)
    tokens = (tokens * (size // max(1, len(tokens)) + 1))[:size]
    model.eval(tokens)


# --- cache -------------------------------------------------------------------------------------

def _jsonable(value) -> bool:
    """Checks if a value can be serialized to JSON."""
    try:
        json.dumps(value)
        return True
    except (TypeError, ValueError):
        return False


def _free_mb(snapshot: Callable[[], object]) -> Optional[int]:
    """
    Calls the snapshot function to retrieve the current free GPU memory in MB.

    Args:
        snapshot: A callable that returns an object containing memory statistics.

    Returns:
        The free memory in MB, or None if the snapshot fails.
    """
    try:
        state = snapshot()
    except Exception:
        return None
    return getattr(state, "free_mb", None) if state is not None else None


def _cache_key(model_path: str, n_ctx: int, kwargs: dict, headroom_mb: int) -> str:
    """
    Generates a unique SHA1 hash key based on model path, size, modification time, context size,
    and load arguments.
    """
    try:
        stat = os.stat(model_path)
        identity = [os.path.realpath(model_path), stat.st_size, int(stat.st_mtime)]
    except OSError:
        identity = [model_path]
    raw = json.dumps([PROBE_VERSION, identity, n_ctx, kwargs, headroom_mb], sort_keys=True, default=str)
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()


def _cache_read(cache_path: Optional[str]) -> dict:
    """Reads the cache file from disk, returning an empty dictionary if it doesn't exist or is invalid."""
    if not cache_path:
        return {}
    try:
        with open(cache_path, encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _cache_lookup(cache_path: Optional[str], key: str, free_mb: Optional[int]) -> Optional[ProbeResult]:
    """
    Checks the cache for a previous result. Returns a cached result if the current GPU memory
    state is consistent with the cached result's conditions.
    """
    entry = _cache_read(cache_path).get(key) if free_mb is not None else None
    if not isinstance(entry, dict) or not isinstance(entry.get("free_mb"), int):
        return None
    if entry.get("fits") and free_mb >= entry["free_mb"]:
        return ProbeResult(FITS, "fitted before with no more free memory", cached=True)
    if not entry.get("fits") and free_mb <= entry["free_mb"]:
        return ProbeResult(NO_FIT, f"did not fit before with {entry['free_mb']} MB free", cached=True)
    return None


def _cache_store(cache_path: Optional[str], key: str, fits: bool, free_mb: Optional[int]) -> None:
    """
    Stores the probe result in the cache file, managing cache size by removing the oldest entries.
    """
    if not cache_path or free_mb is None:
        return
    data = _cache_read(cache_path)
    data[key] = {"fits": fits, "free_mb": free_mb, "at": int(time.time())}
    if len(data) > CACHE_LIMIT:
        newest = sorted(data.items(), key=lambda item: item[1].get("at", 0) if isinstance(item[1], dict) else 0)
        data = dict(newest[-CACHE_LIMIT:])
    tmp = f"{cache_path}.{os.getpid()}.tmp"
    try:
        os.makedirs(os.path.dirname(cache_path) or ".", exist_ok=True)
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
        os.replace(tmp, cache_path)
    except OSError:
        try:
            os.remove(tmp)
        except OSError:
            pass


if __name__ == "__main__":
    _child_main()