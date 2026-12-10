"""
Run the Brain Server as a background service (``ai service``): a systemd user service on Linux,
a Task Scheduler task on Windows. The service always starts ``ai server`` with no model loaded.
"""
import sys
from typing import Optional

from ai.system_service.base import ServiceBackend, ServiceError, ServiceStatus
from ai.services.locale_service import LocaleService


def _t(key: str, /, **kwargs: object) -> str:
    return LocaleService.get_instance().get(f"system_service.{key}", **kwargs)


def get_backend(root: Optional[str] = None, platform: str = sys.platform) -> ServiceBackend:
    """The backend for this platform. Raises ServiceError where there is none (macOS...)."""
    if platform.startswith("linux"):
        from ai.system_service.systemd import SystemdUserBackend
        return SystemdUserBackend()
    if platform == "win32":
        from ai.system_service.windows_task import WindowsTaskBackend
        return WindowsTaskBackend(root=root)
    raise ServiceError(_t("error.service_not_supported", platform=platform))


__all__ = ["get_backend", "ServiceBackend", "ServiceError", "ServiceStatus"]
