import os
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional

from ai.services.directory_manager import DirectoryManager
import ai.functions as func
from ai.services.locale_service import LocaleService

try:  # Unix: the registry files are guarded by flock
    import fcntl
except ImportError:  # Windows: no flock; liveness is checked through the PID only
    fcntl = None


def _t(key: str, /, **kwargs: object) -> str:
    """
    Translates a key using the LocaleService.

    Args:
        key (str): The translation key.
        **kwargs: Additional arguments to pass to the locale service.

    Returns:
        str: The translated string.
    """
    return LocaleService.get_instance().get(f"services.process_manager.{key}", **kwargs)


def _try_lock(handle, exclusive: bool) -> bool:
    """
    Attempts to acquire a non-blocking flock on an open file handle.

    Args:
        handle: The open file handle.
        exclusive (bool): If True, attempts an exclusive lock (LOCK_EX); otherwise, a shared lock (LOCK_SH).

    Returns:
        bool: True if the lock was successfully taken, False if it was blocked.
    """
    if fcntl is None:
        return True
    try:
        fcntl.flock(handle.fileno(), (fcntl.LOCK_EX if exclusive else fcntl.LOCK_SH) | fcntl.LOCK_NB)
        return True
    except BlockingIOError:
        return False


def _unlock(handle) -> None:
    """
    Releases the flock on an open file handle if fcntl is available.

    Args:
        handle: The open file handle.
    """
    if fcntl is not None:
        fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


def _windows_process_running(pid: int) -> bool:
    """
    Checks if a process with the given PID is currently running on Windows without terminating it.

    Args:
        pid (int): The Process ID to check.

    Returns:
        bool: True if the process is still active, False otherwise.
    """
    import ctypes
    from ctypes import wintypes

    PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
    STILL_ACTIVE = 259
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, int(pid))
    if not handle:
        return ctypes.get_last_error() == 5  # ERROR_ACCESS_DENIED: exists, owned by someone else
    try:
        code = wintypes.DWORD()
        if not kernel32.GetExitCodeProcess(handle, ctypes.byref(code)):
            return True
        return code.value == STILL_ACTIVE
    finally:
        kernel32.CloseHandle(handle)

# Project root this instance runs from (src/ai/services/process_manager.py -> root).
_INSTALL_PATH = str(Path(__file__).resolve().parents[3])


class ProcessManager:
    """
    Registry entry for a running JARVIS instance.

    Each instance holds an exclusive ``flock`` on ``pids/<pid>.pid`` for its whole life and keeps
    a short plain-text status in it, one ``key: value`` per line::

        pid:      3868145
        mode:     agent
        install:  /home/user/Code/ai
        cwd:      /home/user/Code/my-project
        command:  agent --resume 3f2a
        started:  2026-11-13 21:02:11
        model:    gemma4
        session:  3f2a9c1e-...                  (agent mode only)
        activity: [3/20] coder: Implement the config parser
        waiting:  server                        (a request without its first token yet)
        endpoint: http://127.0.0.1:9999        (server mode only)

    Other instances read these files (``list_instances``) to know what is running; a file whose
    lock can be taken belongs to a dead process and is removed.
    """
    FIELDS = ("pid", "mode", "install", "cwd", "command", "started", "model", "session", "activity", "waiting", "endpoint")
    MAX_VALUE_LENGTH = 200

    _state: Dict[str, str] = {}
    _instance = None

    @staticmethod
    def is_process_running(pid):
        """
        Checks if a process with the given PID is currently running.

        Args:
            pid (int): The Process ID to check.

        Returns:
            bool: True if the process is running, False otherwise.
        """
        if os.name == "nt":
            try:
                return _windows_process_running(pid)
            except Exception:
                return True  # unknown: never treat a live instance as stale
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return False
        except PermissionError:
            return True  # exists, owned by another user
        except OSError:
            return False
        return True

    @staticmethod
    def get_current_process_id():
        """
        Retrieves the Process ID of the current running process.

        Returns:
            int: The current process ID.
        """
        return os.getpid()

    @staticmethod
    def _clean_value(value) -> str:
        """
        Collapses a value to one line of bounded length so it can never break the file format.

        Args:
            value: The value to clean.

        Returns:
            str: The cleaned and truncated string.
        """
        text = " ".join(str(value if value is not None else "").split())
        if len(text) > ProcessManager.MAX_VALUE_LENGTH:
            text = text[:ProcessManager.MAX_VALUE_LENGTH - 1] + "..."
        return text

    @staticmethod
    def serialize(state: Dict[str, str]) -> str:
        """
        Renders a state dict as aligned ``key: value`` lines, in FIELDS order.

        Args:
            state (Dict[str, str]): The state dictionary to serialize.

        Returns:
            str: The serialized string content.
        """
        width = max(len(k) for k in ProcessManager.FIELDS) + 1
        lines = [f"{(key + ':').ljust(width)} {state[key]}" for key in ProcessManager.FIELDS if key in state]
        return "\n".join(lines) + "\n"

    @staticmethod
    def parse(text: str) -> Dict[str, str]:
        """
        Parses ``key: value`` lines, splitting on the first colon only (values may contain colons).

        Args:
            text (str): The raw text content from the PID file.

        Returns:
            Dict[str, str]: A dictionary representing the parsed state.
        """
        state = {}
        for line in text.splitlines():
            key, sep, value = line.partition(":")
            if sep and key.strip():
                state[key.strip()] = value.strip()
        return state

    @staticmethod
    def set_state(key, value):
        """
        Sets one status field and saves it if this process holds its PID lock.

        Args:
            key (str): One of ``ProcessManager.FIELDS``.
            value: The value; reduced to a single line of at most MAX_VALUE_LENGTH characters.

        Raises:
            ValueError: If ``key`` is not a known field.
        """
        if key not in ProcessManager.FIELDS:
            raise ValueError(f"Unknown process state field '{key}'. Allowed: {', '.join(ProcessManager.FIELDS)}")
        value = ProcessManager._clean_value(value)
        if ProcessManager._state.get(key) == value:
            return
        ProcessManager._state[key] = value
        if ProcessManager._instance is not None and ProcessManager._instance.lock_handle is not None:
            ProcessManager.save()

    @staticmethod
    def get_state(key, default: str = "") -> str:
        """
        The value of one status field of this process (``default`` when not set).

        Args:
            key (str): The field key to retrieve.
            default (str): The value to return if the key is not found.

        Returns:
            str: The stored value for the key.
        """
        return ProcessManager._state.get(key, default)

    @staticmethod
    def save():
        """
        Writes the current state to the PID file of the active ProcessManager instance.
        """
        if ProcessManager._instance:
            ProcessManager._instance.write(ProcessManager.serialize(ProcessManager._state))
        else:
            func.error(_t("error.process_manager_save_error"))

    @staticmethod
    def list_instances(pid_directory: str) -> List[Dict[str, str]]:
        """
        Returns the status of every live instance registered in ``pid_directory``.

        A PID file whose lock can be taken and whose process is gone is stale and gets removed.
        A file being created right now (lock not yet held) belongs to a live PID, so it is kept.

        Args:
            pid_directory: The directory holding the ``<pid>.pid`` files.

        Returns:
            List[Dict[str, str]]: One state dict per live instance, sorted by PID.
        """
        instances = []
        if not os.path.isdir(pid_directory):
            return instances

        for name in os.listdir(pid_directory):
            stem, ext = os.path.splitext(name)
            if ext != ".pid" or not stem.isdigit():
                continue
            pid, path = int(stem), os.path.join(pid_directory, name)
            try:
                with open(path, "r") as handle:
                    unlocked = _try_lock(handle, exclusive=False)
                    stale = unlocked and not ProcessManager.is_process_running(pid)
                    state = {} if stale else ProcessManager.parse(handle.read())
                if stale:
                    os.remove(path)  # once closed: Windows cannot delete an open file
                    continue
            except FileNotFoundError:
                continue  # its owner shut down while we were listing
            except OSError as e:
                func.debug(f"ProcessManager: cannot read {path}: {e}")
                continue
            state.setdefault("pid", str(pid))
            instances.append(state)

        return sorted(instances, key=lambda s: int(s["pid"]) if s["pid"].isdigit() else 0)

    def __init__(self, directory_manager: DirectoryManager):
        """
        Initializes the ProcessManager instance.

        Args:
            directory_manager (DirectoryManager): The manager responsible for file system operations.
        """
        self.directory_manager = directory_manager
        self.process_id = os.getpid()
        self.pid_file = None
        self.lock_handle = None
        ProcessManager._instance = self

    def write(self, content):
        """
        Writes the provided content to the associated PID file handle, ensuring atomicity.

        Args:
            content (str): The serialized content to write.

        Raises:
            RuntimeError: If the process lock handle is not active.
        """
        if self.lock_handle is None:
            raise RuntimeError(_t("error.process_lock_not_active"))

        self.lock_handle.seek(0)
        self.lock_handle.truncate(0)
        self.lock_handle.write(str(content))
        self.lock_handle.flush()
        os.fsync(self.lock_handle.fileno())

    def start(self):
        """
        Registers this instance: takes an exclusive lock on its PID file and writes the initial status.

        Fields set before ``start`` (e.g. ``mode``) are kept.

        Raises:
            RuntimeError: If the PID file is already locked.
        """
        self.pid_file = os.path.join(self.directory_manager.get_pid_directory(), f"{self.process_id}.pid")

        if self.lock_handle is not None:
            self.shutdown()

        pid_directory = os.path.dirname(self.pid_file)
        if not os.path.exists(pid_directory):
            os.makedirs(pid_directory, exist_ok=True)

        self.lock_handle = open(self.pid_file, "w+")
        if not _try_lock(self.lock_handle, exclusive=True):
            self.lock_handle.close()
            self.lock_handle = None
            raise RuntimeError(_t("error.process_already_running", process_id=self.process_id))

        ProcessManager._state.update({
            "pid": str(self.process_id),
            "install": _INSTALL_PATH,
            "started": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        })
        ProcessManager._instance = self  # the registered instance is the one later saves go to
        self.write(ProcessManager.serialize(ProcessManager._state))

    def shutdown(self):
        """
        Gracefully shuts down the process instance: removes the PID file and releases the lock.

        With flock the file is removed first, so a lister never sees it unlocked while it still
        exists. Windows has no flock and cannot delete an open file, so there it is closed first;
        a lister that sees it in between finds the PID alive and keeps it.
        """
        if fcntl is not None:
            self._remove_pid_file()

        if self.lock_handle is not None:
            try:
                _unlock(self.lock_handle)
            finally:
                self.lock_handle.close()
                self.lock_handle = None

        self._remove_pid_file()

    def _remove_pid_file(self):
        """
        Deletes this instance's PID file, once; never raises, as it runs on the way out.

        On Windows a lister reading the file at that moment blocks the delete: the file is then
        left behind and the next lister removes it, since its process is gone.
        """
        if not self.pid_file:
            return
        try:
            os.remove(self.pid_file)
        except FileNotFoundError:
            pass
        except OSError as e:
            func.debug(f"ProcessManager: cannot remove {self.pid_file}: {e}")
        self.pid_file = None