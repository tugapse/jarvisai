import os
import time
import errno
import datetime

from ai.config import ProgramConfig,ProgramSetting
from ai.services.directory_manager import DirectoryManager
from ai.services.locale_service import LocaleService


def _t(key: str, /, **kwargs: object) -> str:
    """
    Retrieves a localized string translation using a provided key.

    Args:
        key: The translation key to look up.
        **kwargs: Additional keyword arguments to pass to the translation service.

    Returns:
        The translated string.
    """
    return LocaleService.get_instance().get(f"extras.thinking_log_manager.{key}", **kwargs)


class ThinkingLogManager:
    """
    Manages a log file for "thinking" content with robust None-type handling.

    This class handles the creation, writing, and reading of logs related to the
    AI's internal thought processes. It ensures thread-safe access to the log files
    using file locking mechanisms.
    """

    DEFAULT_LOG_SUBDIR = os.path.join("Ai", "logs", "thinking")
    DEFAULT_FILENAME = "thinking_process.log"

    def __init__(
        self,
        log_file_name: str = None,
        max_lock_wait_time: int = 10,
        lock_poll_interval: float = 0.1,
    ):
        """
        Initializes the ThinkingLogManager.

        Args:
            log_file_name: Optional custom name for the log file. Defaults to "thinking_process.log".
            max_lock_wait_time: Maximum time in seconds to wait when acquiring a file lock.
            lock_poll_interval: Time in seconds to pause between lock attempts.
        """
        self.max_lock_wait_time = max_lock_wait_time
        self.lock_poll_interval = lock_poll_interval
        self._lock_fd = None

        # If history.get_log_path() returns None, fallback to default
        actual_name = log_file_name if log_file_name else self.DEFAULT_FILENAME
        
        # Ensure we are working with a string before calling .replace()
        sanitized_file_name = str(actual_name).replace(" ", "_")
        if not sanitized_file_name.endswith(".log"):
            sanitized_file_name += ".log"

        self.log_file_name = sanitized_file_name

        # Access ProgramConfig safely
        directory = DirectoryManager()
        base_log_dir = directory.get_system_logs_directory()
        self.log_dir = os.path.join(base_log_dir, "thinking")
        os.makedirs(self.log_dir, exist_ok=True)

        self.log_file_path = os.path.join(self.log_dir, self.log_file_name)
        
        # Determine the active log path safely
        active_base = base_log_dir if base_log_dir else self.log_dir
        self._default_log_filename = os.path.join(active_base, "active_thinking_process.log")
        
        self.lock_file_path = f"{self.log_file_path}.lock"

    def _acquire_write_lock(self):
        """
        Attempts to acquire an exclusive write lock on the log file using file system primitives.

        Raises:
            TimeoutError: If the lock cannot be acquired within max_lock_wait_time.
            IOError: If any other file system error occurs during locking.
        """
        start_time = time.time()
        while True:
            try:
                self._lock_fd = os.open(
                    self.lock_file_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY
                )
                os.close(self._lock_fd)
                self._lock_fd = None
                return True
            except OSError as e:
                if e.errno == errno.EEXIST:
                    if time.time() - start_time > self.max_lock_wait_time:
                        raise TimeoutError(f"Lock timeout: {self.log_file_path}")
                    time.sleep(self.lock_poll_interval)
                else:
                    raise IOError(f"Lock error: {e}")

    def _release_write_lock(self):
        """
        Releases the write lock by removing the associated lock file.
        """
        try:
            if os.path.exists(self.lock_file_path):
                os.remove(self.lock_file_path)
        except OSError:
            pass

    def write_thinking_log(self, content: str):
        """
        Writes the provided content to both the specific log file and the active session log.

        Args:
            content: The string content to be appended to the logs.
        """
        try:
            self._acquire_write_lock()
            with open(self.log_file_path, "a", encoding="utf-8") as f:
                f.write(content)
            with open(self._default_log_filename, "a", encoding="utf-8") as f:
                f.write(content)
        except (TimeoutError, IOError) as e:
            print(_t("status.log_write_error", e=e))
        finally:
            self._release_write_lock()

    def write_session_header(self, tags: str = ""):
        """
        Writes a session start header to both the specific log file and the active session log.

        Args:
            tags: Optional string containing tags for the session header.
        """
        try:
            self._acquire_write_lock()
            timestamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            header = f"\n--- Session Start ({tags}): {timestamp} ---\n\n"
            
            with open(self.log_file_path, "a", encoding="utf-8") as f:
                f.write(header)
            with open(self._default_log_filename, "w", encoding="utf-8") as f:
                f.write(header)
        except (TimeoutError, IOError):
            pass
        finally:
            self._release_write_lock()

    def read_thinking_log(self) -> str:
        """
        Reads and returns the entire content of the specific thinking log file.

        Returns:
            The content of the log file as a string, or an empty string if the file does not exist or an error occurs.
        """
        if not os.path.exists(self.log_file_path):
            return ""
        try:
            with open(self.log_file_path, "r", encoding="utf-8") as f:
                return f.read()
        except IOError:
            return ""