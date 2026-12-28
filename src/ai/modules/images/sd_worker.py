"""
Child process that holds one stable-diffusion.cpp model: ``python -m ai.modules.images.sd_worker``.

Protocol: one JSON object per line. The parent writes requests to stdin; the worker answers on
its original stdout, which it keeps for itself: the C++ library prints its logs to fd 1, so fd 1
is pointed at stderr before anything is loaded.

  -> {"op": "load", "config": {name, files, engine_options}}
  <- {"event": "loading", "detail": "..."} ... {"event": "ready", "load_s": 12.3}
  -> {"op": "generate", "job": {prompt, negative_prompt, n, width, height, steps, cfg_scale, seed, sample_method?}}
  <- {"event": "progress", "image": 1, "step": 3, "steps": 8} ...
     {"event": "images", "images": [{"png_b64": "...", "seed": 42}], "generate_s": 15.2}
  -> {"op": "quit"}
  Any failure: {"event": "error", "message": "..."} (the worker stays up for the next request).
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
    return LocaleService.get_instance().get(f"modules.images.sd_worker.{key}", **kwargs)


def open_b64_image(data: str):
    from PIL import Image
    image = Image.open(io.BytesIO(base64.b64decode(data)))
    return image.convert("RGB")


def free_vram_mb():
    """Free memory of the first NVIDIA GPU in MB (nvidia-smi), or None when it cannot be read."""
    try:
        out = subprocess.run(["nvidia-smi", "--query-gpu=memory.free", "--format=csv,noheader,nounits"],
                             capture_output=True, text=True, timeout=10, check=False).stdout.split()
        return int(out[0]) if out else None
    except (OSError, ValueError, subprocess.SubprocessError):
        return None


def use_vae_tiling(job: dict, free_mb=None) -> bool:
    """True/False as asked; "auto": tiles when the GPU has less free memory than the job's threshold."""
    setting = job.get("vae_tiling", "auto")
    if setting != "auto":
        return bool(setting)
    free_mb = free_vram_mb() if free_mb is None else free_mb
    return free_mb is not None and free_mb < int(job.get("vae_tiling_min_free_mb", 7500))


class Worker:
    def __init__(self, out):
        self._out = out
        self.sd = None
        self.lora_tags = ""  # "<lora:/path:1.0> ..." appended to every prompt
        self.image_index = 0

    def send(self, event: str, **data) -> None:
        self._out.write(json.dumps({"event": event, **data}) + "\n")
        self._out.flush()

    def load(self, config: dict) -> None:
        from ai.modules.images.image_config import resolve_file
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
            if job.get("flow_shift") is not None:
                kwargs["flow_shift"] = float(job["flow_shift"])
            images = self.sd.generate_image(**kwargs)
            buffer = io.BytesIO()
            images[0].save(buffer, format="PNG")
            results.append({"png_b64": base64.b64encode(buffer.getvalue()).decode("ascii"), "seed": image_seed})
        self.send("images", images=results, generate_s=round(time.time() - start, 1), vae_tiling=tiling)

    def _progress(self, step: int, steps: int, _time: float) -> None:
        try:
            self.send("progress", image=self.image_index, step=int(step), steps=int(steps))
        except Exception:
            pass  # progress is informative only

    def serve(self, lines) -> None:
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
    Linux: the kernel kills this worker when the server dies, even abruptly (SIGKILL, crash) and in
    the middle of a generation, so a dead server never leaves GBs of VRAM held. Elsewhere the worker
    still exits on stdin EOF once its current job ends.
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
    True when the server died before prctl took effect, so this worker was re-parented. It compares
    with the pid the server recorded at spawn time, not with 1: in a container the server itself
    can be PID 1.
    """
    if not expected:
        return False
    try:
        return ppid != int(expected)
    except ValueError:
        return False


def main() -> None:
    die_with_parent()
    # Keep the real stdout for the protocol; everything else printed to fd 1 goes to stderr.
    protocol = os.fdopen(os.dup(1), "w", encoding="utf-8", buffering=1)
    os.dup2(2, 1)
    sys.stdout = sys.stderr
    Worker(protocol).serve(sys.stdin)


if __name__ == "__main__":
    main()
