"""The interface every platform backend implements, and what ``status()`` returns."""
import subprocess
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Callable, List, Optional, Sequence, Tuple

from ai.system_service.launcher import Launch
from ai.services.locale_service import LocaleService


def _t(key: str, /, **kwargs: object) -> str:
    return LocaleService.get_instance().get(f"system_service.base.{key}", **kwargs)


class ServiceError(Exception):
    """A service operation failed; the message is meant for the user."""


@dataclass
class ServiceStatus:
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
    """One way of running the Brain Server in the background (systemd, Task Scheduler)."""

    #: Shown in messages: "systemd user service", "Task Scheduler task".
    kind = ""

    def __init__(self, runner: Optional[Runner] = None):
        self._runner = runner or subprocess.run

    def run(self, command: Sequence[str], check: bool = True) -> subprocess.CompletedProcess:
        """Runs a platform command and captures its output; ``check`` raises ServiceError on failure."""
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
        """None when this backend works here, else why it doesn't."""

    @abstractmethod
    def render(self, launch: Launch, boot: bool = False) -> str:
        """The service definition (unit file, task XML) for ``launch``, without installing it."""

    @abstractmethod
    def install(self, launch: Launch, boot: bool = False) -> str:
        """Writes/registers the definition and turns on autostart. Returns where it went."""

    @abstractmethod
    def uninstall(self) -> None:
        """Stops the service and removes its definition."""

    @abstractmethod
    def start(self) -> None: ...

    @abstractmethod
    def stop(self) -> None: ...

    def restart(self) -> None:
        self.stop()
        self.start()

    @abstractmethod
    def enable(self) -> None:
        """Turns autostart on and starts it now."""

    @abstractmethod
    def disable(self) -> None:
        """Turns autostart off and stops it now (the definition stays)."""

    @abstractmethod
    def status(self) -> ServiceStatus: ...

    @abstractmethod
    def logs(self, lines: int = 100, follow: bool = False) -> int:
        """Prints the last ``lines`` log lines (and keeps following with ``follow``). Returns an exit code."""

    def notes(self, launch: Launch, boot: bool = False) -> List[str]:
        """Extra things the user should know after an install."""
        return []
