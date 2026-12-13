"""
This script runs as a dedicated worker process for Stable Diffusion inference. It listens for JSON requests on standard input (stdin) to load models, generate images, and handle control commands. It communicates results and progress back to its parent process via its standard output (stdout).
"""
import base64
import io
import json
import os
import random
import subprocess
import sys
import time
from typing import Optional
from ai.services.locale_service import LocaleService

# Set by the server when it starts this worker: its own pid, to tell when it has died.
PARENT_PID_ENV = "JARVIS_SD_PARENT_PID"


def _t(key: str, /, **kwargs: object) -> str:
    """
    Retrieves a localized string translation using the LocaleService.

    Args:
        key: The translation key.
        **kwargs: Additional arguments to pass to the locale service.

    Returns:
        The translated string.
    """
    return LocaleService.get_instance().get(f"core.images.sd_worker.{key}", **kwargs)


def open_b64_image(data: str):
    """
    Decodes a base64 encoded string and opens it as a PIL Image object, ensuring it is in RGB format.

    Args:
        data: The base64 encoded string representing the image data.

    Returns:
        A PIL Image object converted to RGB mode.
    """
    from PIL import Image
    image = Image.open(io.BytesIO(base64.b64decode(data)))
    return image.convert("RGB")


def free_vram_mb():
    """
    Queries nvidia-smi to determine the free memory on the first NVIDIA GPU.

    Returns:
        The free memory in MB as an integer, or None if the command fails or cannot be read.
    """
    try:
        out = subprocess.run(["nvidia-smi", "--query-gpu=memory.free", "--format=csv,noheader,nounits"],
                             capture_output=True, text=True, timeout=10, check=False).stdout.split()
        return int(out[0]) if out else None
    except (OSError, ValueError, subprocess.SubprocessError):
        return None


def use_vae_tiling(job: dict, free_mb=None) -> bool:
    """
    Determines if VAE tiling should be used based on job settings and current GPU memory.

    Args:
        job: The job dictionary containing configuration parameters.
        free_mb: Optional pre-fetched free VRAM in MB.

    Returns:
        True if VAE tiling should be used, False otherwise.
    """
    setting = job.get("vae_tiling", "auto")
    if setting != "auto":
        return bool(setting)
    free_mb = free_vram_mb() if free_mb is None else free_mb
    return free_mb is not None and free_mb < int(job.get("vae_tiling_min_free_mb", 7500))


class Worker:
    """
    Manages the lifecycle and execution of Stable Diffusion tasks within a single process.

    This class handles loading models, processing generation requests, and reporting progress.
    """
    def __init__(self, out):
        """
        Initializes the Worker instance.

        Args:
            out: The file-like object used for sending protocol messages (stdout).
        """
        self._out = out
        self.sd = None
        self.lora_tags = ""  # "<lora:/path:1.0> ..." appended to every prompt
        self.image_index = 0

    def send(self, event: str, **data) -> None:
        """
        Sends a structured event message to the parent process via the output stream.

        Args:
            event: The type of event being reported (e.g., "loading", "images").
            **data: Arbitrary keyword arguments containing event-specific data.
        """
        self._out.write(json.dumps({"event": event, **data}) + "\n")
        self._out.flush()

    def load(self, config: dict) -> None:
        """
        Loads the Stable Diffusion model and associated assets based on the provided configuration.

        Args:
            config: A dictionary containing model paths, engine options, and lora definitions.
        """
        from ai.core.images.image_config import resolve_file
        from stable_diffusion_cpp import StableDiffusion

        start = time.time()
        paths = {}
        for key, spec in (config.get("files") or {}).items():
            label = spec if isinstance(spec, str) else f"{spec['repo_id']}/{spec['filename']}"
            self.send("loading", detail=f"file {label}")
            paths[key] = resolve_file(spec)
        tags = []
        for lora in config.get("loras") or []:
            spec = lora.get("path") or {"repo_id": lora["repo_id"], "filename": lora["filename"]}
            label = spec if isinstance(spec, str) else f"{spec['repo_id']}/{spec['filename']}"
            self.send("loading", detail=f"lora {label}")
            tags.append(f"<lora:{resolve_file(spec)}:{float(lora.get('strength', 1.0)):g}>")
        self.lora_tags = " ".join(tags)
        self.send("loading", detail="model")
        self.sd = StableDiffusion(**paths, **(config.get("engine_options") or {}))
        self.send("ready", load_s=round(time.time() - start, 1))

    def generate(self, job: dict) -> None:
        """
        Executes the image generation process based on the job parameters.

        Args:
            job: A dictionary containing generation parameters (prompt, width, steps, etc.).

        Raises:
            RuntimeError: If the model has not been loaded before generation is attempted.
        """
        if self.sd is None:
            raise RuntimeError(_t("error.no_model_loaded"))
        start = time.time()
        seed = int(job.get("seed", -1))
        if seed < 0:
            seed = random.randint(0, 2**31 - 1)
        tiling = use_vae_tiling(job)
        prompt = f"{job['prompt']} {self.lora_tags}".strip()
        refs = [open_b64_image(data) for data in job.get("ref_images") or []]
        results = []
        for index in range(int(job.get("n", 1))):
            self.image_index = index + 1
            image_seed = seed + index
            kwargs = dict(prompt=prompt, negative_prompt=job.get("negative_prompt", ""),
                          width=job["width"], height=job["height"], cfg_scale=job["cfg_scale"],
                          sample_steps=job["steps"], seed=image_seed, progress_callback=self._progress,
                          vae_tiling=tiling)
            if refs:
                kwargs["ref_images"] = refs
            if job.get("sample_method"):
                kwargs["sample_method"] = job["sample_method"]
            images = self.sd.generate_image(**kwargs)
            buffer = io.BytesIO()
            images[0].save(buffer, format="PNG")
            results.append({"png_b64": base64.b64encode(buffer.getvalue()).decode("ascii"), "seed": image_seed})
        self.send("images", images=results, generate_s=round(time.time() - start, 1), vae_tiling=tiling)

    def _progress(self, step: int, steps: int, _time: float) -> None:
        """
        Callback function used by the StableDiffusion engine to report generation progress.

        Args:
            step: The current step in the generation process.
            steps: The total number of steps configured for the generation.
            _time: The time elapsed during the current step (unused in this implementation).
        """
        try:
            self.send("progress", image=self.image_index, step=int(step), steps=int(steps))
        except Exception:
            pass  # progress is informative only

    def serve(self, lines) -> None:
        """
        Processes incoming lines (JSON requests) from stdin until a 'quit' command is received.

        Args:
            lines: An iterable of strings, where each string is a JSON request line.
        """
        for line in lines:
            line = line.strip()
            if not line:
                continue
            try:
                request = json.loads(line)
                op = request.get("op")
                if op == "quit":
                    return
                if op == "load":
                    self.load(request["config"])
                elif op == "generate":
                    self.generate(request["job"])
                else:
                    self.send("error", message=_t("error.unknown_op", op=op))
            except Exception as e:
                self.send("error", message=f"{type(e).__name__}: {e}")


def die_with_parent() -> None:
    """
    Sets up process death signals on Linux. This ensures that if the parent server
    dies (even abruptly), the worker process is killed by the kernel, preventing
    VRAM leaks.
    """
    if not sys.platform.startswith("linux"):
        return
    try:
        import ctypes
        import signal
        PR_SET_PDEATHSIG = 1
        ctypes.CDLL("libc.so.6", use_errno=True).prctl(PR_SET_PDEATHSIG, signal.SIGKILL)
        if parent_gone(os.getppid(), os.environ.get(PARENT_PID_ENV)):
            os._exit(0)
    except Exception:
        pass


def parent_gone(ppid: int, expected: Optional[str]) -> bool:
    """
    Checks if the parent process has died before the process death signal handler could take effect.

    Args:
        ppid: The current process's parent PID.
        expected: The PID the server recorded at spawn time, expected to match the parent.

    Returns:
        True if the current parent PID does not match the expected PID, suggesting the server died early.
    """
    if not expected:
        return False
    try:
        return ppid != int(expected)
    except ValueError:
        return False


def main() -> None:
    """
    The main entry point for the worker process.

    It configures file descriptors to ensure protocol communication uses stdout/stderr correctly,
    sets up the death signal handler, and starts the Worker to process stdin requests.
    """
    die_with_parent()
    # Keep the real stdout for the protocol; everything else printed to fd 1 goes to stderr.
    protocol = os.fdopen(os.dup(1), "w", encoding="utf-8", buffering=1)
    os.dup2(2, 1)
    sys.stdout = sys.stderr
    Worker(protocol).serve(sys.stdin)


if __name__ == "__main__":
    main()