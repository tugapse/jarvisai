"""
``ai service run``: what the service definition starts.

- Sets the service environment: the AI folder (``--root``), ``<AI>/user/config/service.env``
  (credentials the service can't get from a login shell), no progress bars, unbuffered UTF-8.
- **Linux**: returns, and ``main`` carries on as ``ai server`` in this process. systemd restarts
  it on failure and collects its output in the journal.
- **Windows**: becomes a small supervisor and never returns. Task Scheduler only retries a task
  that fails to *start*, not one that crashes later, so the supervisor restarts ``ai server`` itself
  and writes its output to ``<AI>/system/logs/service.log``. The server runs in a job object that
  dies with the supervisor, so ending the task ends the server too.
"""
import json
import os
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional

from ai.system_service import launcher
from ai.services.locale_service import LocaleService


def _t(key: str, /, **kwargs: object) -> str:
    return LocaleService.get_instance().get(f"system_service.runner.{key}", **kwargs)


LOG_NAME = "service.log"
STATE_NAME = "service.json"
LOG_MAX_BYTES = 5 * 1024 * 1024

# Crash handling: wait RESTART_DELAY seconds between restarts; give up after MAX_CRASHES crashes
# within CRASH_WINDOW seconds (the task then shows as stopped and `ai service logs` says why).
RESTART_DELAY = 3
MAX_CRASHES = 5
CRASH_WINDOW = 120


def ai_root(root: Optional[str] = None, environ: Optional[Dict[str, str]] = None) -> str:
    """The AI folder, resolved like ProgramConfig does (AI_ASSISTANT_DIRECTORY, else ~/Ai)."""
    environ = os.environ if environ is None else environ
    root = root or environ.get("AI_ASSISTANT_DIRECTORY") or os.path.join(os.path.expanduser("~"), "Ai")
    return os.path.abspath(os.path.expanduser(root))


def env_file(root: str) -> str:
    return os.path.join(root, "user", "config", "service.env")


def logs_dir(root: str) -> str:
    return os.path.join(root, "system", "logs")


def read_env_file(path: str) -> Dict[str, str]:
    """``KEY=VALUE`` lines (``#`` comments, optional ``export`` and quotes). Missing file: empty."""
    values = {}
    try:
        with open(path, encoding="utf-8") as f:
            lines = f.read().splitlines()
    except OSError:
        return values
    for line in lines:
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        if key.startswith("export "):
            key = key[len("export "):].strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        if key:
            values[key] = value
    return values


def prepare(args, environ=None) -> None:
    """Sets up the service environment; on Windows runs the supervisor and exits."""
    environ = os.environ if environ is None else environ
    root = ai_root(getattr(args, "service_root", None), environ)
    environ["AI_ASSISTANT_DIRECTORY"] = root
    for key, value in launcher.RUNTIME_ENV.items():
        environ.setdefault(key, value)
    environ.update(read_env_file(env_file(root)))
    if sys.platform == "win32":
        sys.exit(supervise(root))


# --- Windows supervisor -------------------------------------------------------------

def rotate_log(path: str, max_bytes: int = LOG_MAX_BYTES) -> None:
    """Keeps one previous log (``service.log.1``) once the log passes ``max_bytes``."""
    try:
        if os.path.getsize(path) > max_bytes:
            os.replace(path, path + ".1")
    except OSError:
        pass


def should_give_up(crash_times: List[float], now: float) -> bool:
    """True after MAX_CRASHES crashes within the last CRASH_WINDOW seconds."""
    return len([t for t in crash_times if now - t <= CRASH_WINDOW]) >= MAX_CRASHES


def write_state(root: str, **state) -> None:
    """``<AI>/system/logs/service.json``: supervisor and server PIDs, for ``ai service status``."""
    try:
        path = os.path.join(logs_dir(root), STATE_NAME)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(state, f, indent=2)
    except OSError:
        pass


def read_state(root: str) -> dict:
    try:
        with open(os.path.join(logs_dir(root), STATE_NAME), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def _kill_on_close_job():
    """A Windows job object that kills its processes when the supervisor's handle closes."""
    try:
        import ctypes
        from ctypes import wintypes

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

        class IO_COUNTERS(ctypes.Structure):
            _fields_ = [(name, ctypes.c_ulonglong) for name in (
                "ReadOperationCount", "WriteOperationCount", "OtherOperationCount",
                "ReadTransferCount", "WriteTransferCount", "OtherTransferCount")]

        class BASIC_LIMITS(ctypes.Structure):
            _fields_ = [("PerProcessUserTimeLimit", ctypes.c_int64), ("PerJobUserTimeLimit", ctypes.c_int64),
                        ("LimitFlags", wintypes.DWORD), ("MinimumWorkingSetSize", ctypes.c_size_t),
                        ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", wintypes.DWORD),
                        ("Affinity", ctypes.c_size_t), ("PriorityClass", wintypes.DWORD),
                        ("SchedulingClass", wintypes.DWORD)]

        class EXTENDED_LIMITS(ctypes.Structure):
            _fields_ = [("BasicLimitInformation", BASIC_LIMITS), ("IoInfo", IO_COUNTERS),
                        ("ProcessMemoryLimit", ctypes.c_size_t), ("JobMemoryLimit", ctypes.c_size_t),
                        ("PeakProcessMemoryUsed", ctypes.c_size_t), ("PeakJobMemoryUsed", ctypes.c_size_t)]

        kernel32.CreateJobObjectW.restype = wintypes.HANDLE
        kernel32.OpenProcess.restype = wintypes.HANDLE
        job = kernel32.CreateJobObjectW(None, None)
        if not job:
            return None
        info = EXTENDED_LIMITS()
        info.BasicLimitInformation.LimitFlags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        if not kernel32.SetInformationJobObject(wintypes.HANDLE(job), 9, ctypes.byref(info), ctypes.sizeof(info)):
            return None

        def assign(pid: int) -> None:
            handle = kernel32.OpenProcess(0x0001 | 0x0100, False, pid)  # TERMINATE | SET_QUOTA
            if handle:
                kernel32.AssignProcessToJobObject(wintypes.HANDLE(job), wintypes.HANDLE(handle))
                kernel32.CloseHandle(wintypes.HANDLE(handle))

        return assign
    except Exception:
        return None


def _hide_console() -> None:
    """The frozen ai.exe is a console program: drop the window it opened at logon."""
    try:
        import ctypes
        ctypes.windll.kernel32.FreeConsole()
    except Exception:
        pass


def supervise(root: str, command: Optional[List[str]] = None, popen=subprocess.Popen,
              sleep=time.sleep, clock=time.monotonic, max_runs: Optional[int] = None) -> int:
    """
    Runs ``ai server`` until it stops cleanly (exit 0: ``/api/v1/shutdown``, Ctrl+C) and restarts
    it after a crash, unless it keeps crashing. Returns the exit code for the task.
    """
    os.makedirs(logs_dir(root), exist_ok=True)
    log_path = os.path.join(logs_dir(root), LOG_NAME)
    command = command or launcher.server_command()
    if sys.platform == "win32":
        _hide_console()
    assign = _kill_on_close_job() if sys.platform == "win32" else None
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    crashes: List[float] = []
    runs = 0
    while True:
        rotate_log(log_path)
        with open(log_path, "a", encoding="utf-8", errors="replace") as log:
            log.write(("\n" + _t("status.service_starting", datetime=datetime.now(), command=' '.join(command)) + "\n"))
            log.flush()
            process = popen(command, stdout=log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                            cwd=str(Path.home()), creationflags=flags)
            if assign:
                assign(process.pid)
            write_state(root, supervisor_pid=os.getpid(), server_pid=process.pid,
                        started=datetime.now().isoformat(timespec="seconds"), restarts=runs)
            code = process.wait()
            runs += 1
            stamp = f"[{datetime.now():%Y-%m-%d %H:%M:%S}] [service]"
            if code == 0:
                log.write((_t("status.service_stopped_cleanly", stamp=stamp) + "\n"))
                write_state(root, supervisor_pid=None, server_pid=None, last_exit=code, restarts=runs - 1)
                return 0
            crashes.append(clock())
            if should_give_up(crashes, clock()) or (max_runs is not None and runs >= max_runs):
                log.write((_t("status.service_crashed_too_often", stamp=stamp, code=code) + "\n"))
                write_state(root, supervisor_pid=None, server_pid=None, last_exit=code, restarts=runs - 1)
                return code or 1
            log.write((_t("status.service_restarting", stamp=stamp, code=code, RESTART_DELAY=RESTART_DELAY) + "\n"))
        sleep(RESTART_DELAY)
