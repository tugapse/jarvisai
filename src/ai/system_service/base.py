"""The interface every platform backend implements, and what ``status()`` returns."""
import subprocess
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Callable, List, Optional, Sequence, Tuple

from ai.system_service.launcher import Launch
from ai.services.locale_service import LocaleService


def _t(key: str, /, **kwargs: object) -> str:
    """
    Translates a localized string key.

    Args:
        key: The localization key to look up.
        **kwargs: Keyword arguments to format into the string.

    Returns:
        The translated string.
    """
    return LocaleService.get_instance().get(f"system_service.base.{key}", **kwargs)


class ServiceError(Exception):
    """
    Exception raised when a service operation fails.

    The message contained within this exception is intended for end-user display.
    """


@dataclass
class ServiceStatus:
    """
    Represents the operational status of a managed service.

    Attributes:
        installed: Whether the service definition is present on the system.
        enabled: Whether the service is configured to start automatically (e.g., on boot/login). Defaults to False.
        active: Whether the service is currently running. Defaults to False.
        state: The platform-specific string describing the service's current state (e.g., "active", "failed", "Running"). Defaults to "not installed".
        pid: The Process ID of the running service instance, if available.
        since: A string indicating when the service started.
        definition: The name or path of the service definition file (e.g., unit file name).
        details: A list of tuples providing additional status details (key-value pairs).
    """
    installed: bool
    enabled: bool = False          # starts on its own (login / boot)
    active: bool = False           # running now
    state: str = "not installed"   # the platform's own word for it (active, failed, Running, Ready...)
    pid: Optional[int] = None
    since: Optional[str] = None
    definition: Optional[str] = None   # unit file / task name
    details: List[Tuple[str, str]] = field(default_factory=list)


Runner = Callable[..., subprocess.CompletedProcess]


class ServiceBackend(ABC):
    """
    Abstract base class defining the interface for platform-specific service management backends
    (e.g., systemd, Task Scheduler).

    This class dictates how services are installed, started, stopped, and queried across different operating systems.
    """

    #: Shown in messages: "systemd user service", "Task Scheduler task".
    kind = ""

    def __init__(self, runner: Optional[Runner] = None):
        """
        Initializes the ServiceBackend.

        Args:
            runner: An optional callable used to execute platform commands. If None, subprocess.run is used.
        """
        self._runner = runner or subprocess.run

    def run(self, command: Sequence[str], check: bool = True) -> subprocess.CompletedProcess:
        """
        Runs a platform command and captures its output.

        Args:
            command: A sequence of strings representing the command and its arguments.
            check: If True, raises ServiceError if the command returns a non-zero exit code.

        Returns:
            The subprocess.CompletedProcess object containing the command's output.

        Raises:
            ServiceError: If the command cannot be found or if it fails (and check is True).
        """
        try:
            result = self._runner(list(command), capture_output=True, text=True)
        except FileNotFoundError as e:
            raise ServiceError(_t("error.command_not_found", command=command[0], e=e)) from e
        if check and result.returncode != 0:
            message = (result.stderr or result.stdout or "").strip()
            raise ServiceError(_t("error.command_failed", command=' '.join(command[:3]), returncode=result.returncode, message=message))
        return result

    @abstractmethod
    def available(self) -> Optional[str]:
        """
        Checks if this backend is supported on the current platform.

        Returns:
            A string describing why the backend is not available, or None if it is available.
        """
        ...

    @abstractmethod
    def render(self, launch: Launch, boot: bool = False) -> str:
        """
        Generates the service definition file content (e.g., unit file content or XML).

        Args:
            launch: The configuration object defining how the service should launch.
            boot: Whether the service should be configured for boot-time startup.

        Returns:
            A string containing the complete service definition.
        """
        ...

    @abstractmethod
    def install(self, launch: Launch, boot: bool = False) -> str:
        """
        Writes/registers the service definition and enables autostart.

        Args:
            launch: The configuration object defining how the service should launch.
            boot: Whether the service should be configured for boot-time startup.

        Returns:
            A string indicating where the service definition was placed or registered.

        Raises:
            ServiceError: If the installation process fails.
        """
        ...

    @abstractmethod
    def uninstall(self) -> None:
        """
        Stops the service and removes its definition from the system.

        Raises:
            ServiceError: If the uninstallation process fails.
        """
        ...

    @abstractmethod
    def start(self) -> None:
        """
        Starts the service immediately.

        Raises:
            ServiceError: If starting the service fails.
        """
        ...

    @abstractmethod
    def stop(self) -> None:
        """
        Stops the running service gracefully.

        Raises:
            ServiceError: If stopping the service fails.
        """
        ...

    def restart(self) -> None:
        """
        Stops the service and then starts it again.

        Raises:
            ServiceError: Propagates errors from stop() or start().
        """
        self.stop()
        self.start()

    @abstractmethod
    def enable(self) -> None:
        """
        Configures the service to start automatically on system boot or user login.

        Raises:
            ServiceError: If enabling the service fails.
        """
        ...

    @abstractmethod
    def disable(self) -> None:
        """
        Disables the service's automatic startup configuration, but keeps the definition installed.

        Raises:
            ServiceError: If disabling the service fails.
        """
        ...

    @abstractmethod
    def status(self) -> ServiceStatus:
        """
        Retrieves the current operational status of the service.

        Returns:
            A ServiceStatus object containing detailed information about the service.
        """
        ...

    @abstractmethod
    def logs(self, lines: int = 100, follow: bool = False) -> int:
        """
        Retrieves the last N log lines from the service.

        Args:
            lines: The maximum number of log lines to retrieve. Defaults to 100.
            follow: If True, the command will stream logs in real-time.

        Returns:
            The exit code of the log retrieval command.
        """
        ...

    def notes(self, launch: Launch, boot: bool = False) -> List[str]:
        """
        Provides supplementary information or warnings to the user after a successful installation.

        Args:
            launch: The configuration object defining how the service should launch.
            boot: Whether the service should be configured for boot-time startup.

        Returns:
            A list of informational strings for the user.
        """
        return []