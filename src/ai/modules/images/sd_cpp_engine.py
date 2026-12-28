"""
Parent side of an image model: starts the sd_worker child process, loads the model there, sends it
generation jobs and stops it to free the GPU. One job at a time (the worker runs one).
"""

import collections
import json
import os
import subprocess
import sys
import threading
from typing import Callable, Optional

import ai.functions as func
from ai.modules.images.image_config import ImageModelConfig
from ai.modules.images.sd_worker import PARENT_PID_ENV
from ai.services.locale_service import LocaleService


def _t(key: str, /, **kwargs: object) -> str:
    return LocaleService.get_instance().get(f"modules.images.sd_cpp_engine.{key}", **kwargs)


ProgressFn = Callable[[dict], None]


WORKER_PYTHON_ENV = "AI_SD_WORKER_PYTHON"  # Python that runs the worker (default: this one)


class ImageEngineError(RuntimeError):
    """The worker failed to load or generate; the message is meant for the user."""


def _src_root() -> str:
    """The folder that holds the ``ai`` package, so the child imports the same code."""
    import ai
    return os.path.dirname(os.path.dirname(os.path.abspath(ai.__file__)))


class SdCppImageEngine:
    QUIT_TIMEOUT = 10.0  # seconds the worker gets to exit before it is killed

    def __init__(self, key: str, config: ImageModelConfig, popen: Optional[Callable] = None):
        self.key = key
        self.config = config
        self._popen = popen or subprocess.Popen
        self._process: Optional[subprocess.Popen] = None
        self._lock = threading.Lock()  # one job (load or generate) talks to the worker at a time
        self._stderr_tail = collections.deque(maxlen=40)
        self.load_s: Optional[float] = None

    @property
    def alive(self) -> bool:
        return self._process is not None and self._process.poll() is None

    # --- process ------------------------------------------------------------------------

    def _start(self) -> None:
        python = os.environ.get(WORKER_PYTHON_ENV) or sys.executable
        if getattr(sys, "frozen", False) and not os.environ.get(WORKER_PYTHON_ENV):
            raise ImageEngineError(_t("error.image_generation_needs_source"))
        env = os.environ.copy()
        env["PYTHONPATH"] = os.pathsep.join(p for p in (_src_root(), env.get("PYTHONPATH", "")) if p)
        env["PYTHONUNBUFFERED"] = "1"
        env[PARENT_PID_ENV] = str(os.getpid())
        self._process = self._popen(
            [python, "-m", "ai.modules.images.sd_worker"],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            text=True, encoding="utf-8", bufsize=1, env=env)
        threading.Thread(target=self._drain_stderr, name=f"sd-worker-stderr-{self.key}", daemon=True).start()

    def _drain_stderr(self) -> None:
        process = self._process
        if process is None or process.stderr is None:
            return
        for line in process.stderr:
            line = line.rstrip()
            if line:
                self._stderr_tail.append(line)
                func.debug(f"[sd-worker {self.key}] {line}")

    def _send(self, request: dict) -> None:
        try:
            self._process.stdin.write(json.dumps(request) + "\n")
            self._process.stdin.flush()
        except (OSError, ValueError, AttributeError) as e:
            raise ImageEngineError(_t("error.worker_not_running", e=e, value1=self._tail())) from e

    def _read_until(self, final: str, on_progress: Optional[ProgressFn]) -> dict:
        """Reads events until ``final`` (returned) or an error (raised)."""
        while True:
            line = self._process.stdout.readline() if self._process and self._process.stdout else ""
            if not line:
                code = self._process.poll() if self._process else None
                raise ImageEngineError(_t("error.worker_stopped", code=code, value1=self._tail()))
            try:
                event = json.loads(line)
            except json.JSONDecodeError:
                func.debug(f"[sd-worker {self.key}] {line.rstrip()}")
                continue
            kind = event.get("event")
            if kind == final:
                return event
            if kind == "error":
                raise ImageEngineError(self._format_worker_error(event.get("message") or _t("error.image_worker_error")))
            if on_progress is not None:
                try:
                    on_progress(event)
                except Exception:
                    pass

    def _format_worker_error(self, message: str) -> str:
        """Turns cryptic C++ wrapper errors (like NULL pointer access on CUDA OOM) into a clear message."""
        tail_lines = list(self._stderr_tail)[-15:]
        joined = "\n".join(tail_lines).lower()
        if "out of memory" in joined or "cudamalloc failed" in joined:
            detail = next((line for line in reversed(tail_lines)
                           if "out of memory" in line.lower() or "cudamalloc failed" in line.lower()), "")
            suffix = f"\n{detail}" if detail else self._tail()
            return _t("error.gpu_out_of_memory", key=self.key) + suffix
        if "null pointer access" in message.lower() and tail_lines:
            return message + self._tail()
        return message

    def _tail(self) -> str:
        if not self._stderr_tail:
            return ""
        return ("\n" + _t("status.worker_tail", _stderr_tail="\n  ".join(list(self._stderr_tail)[-8:])))

    # --- public -------------------------------------------------------------------------

    def load(self, on_progress: Optional[ProgressFn] = None) -> float:
        """Starts the worker and loads the model (downloading its files the first time). Returns seconds."""
        with self._lock:
            if self.alive and self.load_s is not None:
                return self.load_s
            self._start()
            try:
                self._send({"op": "load", "config": self.config.to_worker()})
                ready = self._read_until("ready", on_progress)
            except Exception:
                self._kill()
                raise
            self.load_s = float(ready.get("load_s") or 0.0)
            return self.load_s

    def generate(self, job: dict, on_progress: Optional[ProgressFn] = None) -> dict:
        """Runs one job: ``{"images": [{"png_b64", "seed"}], "generate_s"}``."""
        with self._lock:
            if not self.alive:
                raise ImageEngineError(_t("error.image_model_not_loaded", key=self.key, value1=self._tail()))
            self._stderr_tail.clear()
            self._send({"op": "generate", "job": job})
            return self._read_until("images", on_progress)

    def cancel(self) -> None:
        """Stops a running job now by killing the worker (the model must be loaded again)."""
        self._kill()

    def unload(self) -> None:
        """Stops the worker; its process exit frees all of its GPU memory."""
        process = self._process
        if process is None:
            return
        if process.poll() is None:
            try:
                process.stdin.write(json.dumps({"op": "quit"}) + "\n")
                process.stdin.flush()
                process.wait(timeout=self.QUIT_TIMEOUT)
            except Exception:
                pass
        self._kill()

    def _kill(self) -> None:
        process, self._process = self._process, None
        self.load_s = None
        if process is None:
            return
        if process.poll() is None:
            process.kill()
            try:
                process.wait(timeout=self.QUIT_TIMEOUT)
            except Exception:
                pass
