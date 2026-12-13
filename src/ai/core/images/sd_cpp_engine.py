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
from ai.core.images.image_config import ImageModelConfig
from ai.core.images.sd_worker import PARENT_PID_ENV
from ai.services.locale_service import LocaleService


def _t(key: str, /, **kwargs: object) -> str:
    """
    Translates a localized string key using the LocaleService.

    :param key: The translation key.
    :param kwargs: Keyword arguments to format the string.
    :return: The translated string.
    """
    return LocaleService.get_instance().get(f"core.images.sd_cpp_engine.{key}", **kwargs)


ProgressFn = Callable[[dict], None]


WORKER_PYTHON_ENV = "AI_SD_WORKER_PYTHON"  # Python that runs the worker (default: this one)


class ImageEngineError(RuntimeError):
    """
    Custom exception raised when the worker fails to load or generate.
    The message is meant for the user.
    """
    pass


def _src_root() -> str:
    """
    Determines the root directory of the 'ai' package, allowing child processes
    to import the same code structure.

    :return: The absolute path to the ai package root.
    """
    import ai
    return os.path.dirname(os.path.dirname(os.path.abspath(ai.__file__)))


class SdCppImageEngine:
    """
    Manages the lifecycle of the SD C++ image generation worker process.

    This class handles starting the worker, sending generation requests,
    and safely shutting down the process to release GPU resources.
    """
    QUIT_TIMEOUT = 10.0  # seconds the worker gets to exit before it is killed

    def __init__(self, key: str, config: ImageModelConfig, popen: Optional[Callable] = None):
        """
        Initializes the image engine.

        :param key: A unique identifier for this engine instance.
        :param config: The configuration object for the image model.
        :param popen: An optional callable to use instead of subprocess.Popen.
        """
        self.key = key
        self.config = config
        self._popen = popen or subprocess.Popen
        self._process: Optional[subprocess.Popen] = None
        self._lock = threading.Lock()  # one job (load or generate) talks to the worker at a time
        self._stderr_tail = collections.deque(maxlen=40)
        self.load_s: Optional[float] = None

    @property
    def alive(self) -> bool:
        """
        Checks if the underlying worker process is currently running.

        :return: True if the process is active, False otherwise.
        """
        return self._process is not None and self._process.poll() is None

    # --- process ------------------------------------------------------------------------

    def _start(self) -> None:
        """
        Starts the child worker process.

        Sets up the necessary environment variables (like PYTHONPATH and PID)
        and launches the worker script.
        :raises ImageEngineError: If the environment is not suitable for running the worker.
        """
        python = os.environ.get(WORKER_PYTHON_ENV) or sys.executable
        if getattr(sys, "frozen", False) and not os.environ.get(WORKER_PYTHON_ENV):
            raise ImageEngineError(_t("error.image_generation_needs_source"))
        env = os.environ.copy()
        env["PYTHONPATH"] = os.pathsep.join(p for p in (_src_root(), env.get("PYTHONPATH", "")) if p)
        env["PYTHONUNBUFFERED"] = "1"
        env[PARENT_PID_ENV] = str(os.getpid())
        self._process = self._popen(
            [python, "-m", "ai.core.images.sd_worker"],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            text=True, encoding="utf-8", bufsize=1, env=env)
        threading.Thread(target=self._drain_stderr, name=f"sd-worker-stderr-{self.key}", daemon=True).start()

    def _drain_stderr(self) -> None:
        """
        Continuously reads and buffers output from the worker's stderr stream.

        This runs in a separate daemon thread to prevent blocking the main process.
        """
        process = self._process
        if process is None or process.stderr is None:
            return
        for line in process.stderr:
            line = line.rstrip()
            if line:
                self._stderr_tail.append(line)
                func.debug(f"[sd-worker {self.key}] {line}")

    def _send(self, request: dict) -> None:
        """
        Sends a JSON request dictionary to the worker process's stdin.

        :param request: The dictionary containing the operation and data.
        :raises ImageEngineError: If the worker process is not running or communication fails.
        """
        try:
            self._process.stdin.write(json.dumps(request) + "\n")
            self._process.stdin.flush()
        except (OSError, ValueError, AttributeError) as e:
            raise ImageEngineError(_t("error.worker_not_running", e=e, value1=self._tail())) from e

    def _read_until(self, final: str, on_progress: Optional[ProgressFn]) -> dict:
        """
        Reads events from the worker's stdout stream until a specific final event is received.

        :param final: The string identifier of the event that signals completion.
        :param on_progress: An optional callback function to receive progress updates.
        :return: The final event dictionary received from the worker.
        :raises ImageEngineError: If the worker stops unexpectedly or reports an error.
        """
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
                raise ImageEngineError(event.get("message") or _t("error.image_worker_error"))
            if on_progress is not None:
                try:
                    on_progress(event)
                except Exception:
                    pass

    def _tail(self) -> str:
        """
        Generates a formatted string containing the last few lines from the worker's stderr.

        :return: A string containing the status tail, or an empty string if no errors were logged.
        """
        if not self._stderr_tail:
            return ""
        return ("\n" + _t("status.worker_tail", _stderr_tail="\n  ".join(list(self._stderr_tail)[-8:])))

    # --- public -------------------------------------------------------------------------

    def load(self, on_progress: Optional[ProgressFn] = None) -> float:
        """
        Starts the worker and loads the model (downloading its files the first time).

        :param on_progress: An optional callback function to receive progress updates during loading.
        :return: The time taken to load the model in seconds.
        :raises ImageEngineError: If the worker fails to start or load the model.
        """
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
        """
        Runs a single generation job on the loaded model.

        :param job: A dictionary describing the generation job (e.g., {"images": [...], "generate_s"}).
        :param on_progress: An optional callback function to receive progress updates during generation.
        :return: The final event dictionary from the worker, typically containing generated images.
        :raises ImageEngineError: If the model is not loaded or the worker encounters an error.
        """
        with self._lock:
            if not self.alive:
                raise ImageEngineError(_t("error.image_model_not_loaded", key=self.key, value1=self._tail()))
            self._send({"op": "generate", "job": job})
            return self._read_until("images", on_progress)

    def cancel(self) -> None:
        """
        Stops a currently running generation job immediately by killing the worker process.

        Note: The model must be reloaded after cancellation.
        """
        self._kill()

    def unload(self) -> None:
        """
        Gracefully stops the worker process.

        This signals the worker to quit, allowing it to free all associated GPU memory.
        If graceful shutdown fails, it forces a kill.
        """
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
        """
        Forcefully terminates the worker process and cleans up state.

        This is used for immediate shutdown or error recovery.
        """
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