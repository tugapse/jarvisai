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
    """
    Translates a key using the LocaleService.

    Args:
        key: The translation key.
        **kwargs: Keyword arguments to pass to the translation function.

    Returns:
        The translated string.
    """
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
    """
    Determines the root directory for the AI service.

    It resolves the path based on provided arguments, environment variables (AI_ASSISTANT_DIRECTORY),
    or defaults to the user's home directory under 'Ai'.

    Args:
        root: An optional explicit root path.
        environ: An optional dictionary of environment variables.

    Returns:
        The absolute path to the AI root directory.
    """
    environ = os.environ if environ is None else environ
    root = root or environ.get("AI_ASSISTANT_DIRECTORY") or os.path.join(os.path.expanduser("~"), "Ai")
    return os.path.abspath(os.path.expanduser(root))


def env_file(root: str) -> str:
    """
    Constructs the full path to the service environment file.

    Args:
        root: The AI service root directory.

    Returns:
        The path to the service.env file.
    """
    return os.path.join(root, "user", "config", "service.env")


def logs_dir(root: str) -> str:
    """
    Constructs the full path to the system logs directory.

    Args:
        root: The AI service root directory.

    Returns:
        The path to the system/logs directory.
    """
    return os.path.join(root, "system", "logs")


def read_env_file(path: str) -> Dict[str, str]:
    """
    Reads environment variables from a KEY=VALUE file.

    It handles comments (#), optional 'export' prefixes, and quoted values.

    Args:
        path: The path to the environment file.

    Returns:
        A dictionary containing the parsed environment variables. Returns an empty
        dictionary if the file cannot be read.
    """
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
    """
    Prepares the service environment before launching the server.

    This function sets up the AI root, merges runtime environment variables,
    and loads settings from the service.env file. On Windows, it immediately
    calls supervise() to start the supervisor process.

    Args:
        args: Arguments object containing service configuration (e.g., service_root).
        environ: Optional dictionary of initial environment variables.

    Raises:
        SystemExit: If running on Windows and the supervisor exits.
    """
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
    """
    Rotates the log file if it exceeds the maximum allowed size.

    It renames the current log to include a '.1' suffix if the size limit is breached.

    Args:
        path: The path to the log file.
        max_bytes: The maximum size before rotation occurs.
    """
    try:
        if os.path.getsize(path) > max_bytes:
            os.replace(path, path + ".1")
    except OSError:
        pass


def should_give_up(crash_times: List[float], now: float) -> bool:
    """
    Determines if the service should stop due to excessive crashes.

    It checks if the number of crashes within the CRASH_WINDOW exceeds MAX_CRASHES.

    Args:
        crash_times: A list of timestamps when crashes occurred.
        now: The current time (monotonic clock value).

    Returns:
        True if the crash threshold has been met, False otherwise.
    """
    return len([t for t in crash_times if now - t <= CRASH_WINDOW]) >= MAX_CRASHES


def write_state(root: str, **state) -> None:
    """
    Writes the current operational state of the service to a JSON file.

    This file is used by status commands to check PIDs and restart counts.

    Args:
        root: The AI service root directory.
        **state: Keyword arguments representing the state data (e.g., supervisor_pid, server_pid).
    """
    try:
        path = os.path.join(logs_dir(root), STATE_NAME)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(state, f, indent=2)
    except OSError:
        pass


def read_state(root: str) -> dict:
    """
    Reads the service operational state from the JSON state file.

    Args:
        root: The AI service root directory.

    Returns:
        A dictionary containing the loaded state, or an empty dictionary if reading fails.
    """
    try:
        with open(os.path.join(logs_dir(root), STATE_NAME), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def _kill_on_close_job():
    """
    Creates a Windows Job Object that automatically terminates child processes
    when the supervisor process handle closes.

    Returns:
        A function that, when called with a PID, assigns the process to the job object,
        or None if creation fails.
    """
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
    """
    Hides the console window associated with the running executable on Windows.
    """
    try:
        import ctypes
        ctypes.windll.kernel32.FreeConsole()
    except Exception:
        pass


def supervise(root: str, command: Optional[List[str]] = None, popen=subprocess.Popen,
              sleep=time.sleep, clock=time.monotonic, max_runs: Optional[int] = None) -> int:
    """
    Runs the AI server process in a supervisory loop on Windows.

    This function ensures the server restarts automatically upon crashing,
    unless the crash rate exceeds predefined limits or a maximum run count is reached.

    Args:
        root: The AI service root directory.
        command: The command and arguments to execute for the server. Defaults to launcher.server_command().
        popen: The subprocess.Popen constructor to use.
        sleep: The time.sleep function to use.
        clock: The time.monotonic function to use for timing.
        max_runs: An optional maximum number of times to attempt running the server.

    Returns:
        The exit code of the server process, or 0 if it shut down cleanly.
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