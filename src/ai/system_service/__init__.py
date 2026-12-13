"""
Run the Brain Server as a background service (``ai service``): a systemd user service on Linux,
a Task Scheduler task on Windows. The service always starts ``ai server`` with no model loaded.
"""
import sys
from typing import Optional

from ai.system_service.base import ServiceBackend, ServiceError, ServiceStatus
from ai.services.locale_service import LocaleService


def _t(key: str, /, **kwargs: object) -> str:
    """
    Translates a given key using the LocaleService.

    :param key: The translation key to look up.
    :param kwargs: Additional keyword arguments to pass to the translation.
    :return: The translated string.
    """
    return LocaleService.get_instance().get(f"system_service.{key}", **kwargs)


def get_backend(root: Optional[str] = None, platform: str = sys.platform) -> ServiceBackend:
    """
    Determines and returns the appropriate service backend for the current platform.

    :param root: An optional root directory path to pass to the backend.
    :param platform: The operating system platform string (e.g., 'linux', 'win32'). Defaults to sys.platform.
    :raises ServiceError: If the platform is not supported (e.g., macOS).
    :return: An instance of ServiceBackend configured for the detected platform.
    """
    if platform.startswith("linux"):
        from ai.system_service.systemd import SystemdUserBackend
        return SystemdUserBackend()
    if platform == "win32":
        from ai.system_service.windows_task import WindowsTaskBackend
        return WindowsTaskBackend(root=root)
    raise ServiceError(_t("error.service_not_supported", platform=platform))


__all__ = ["get_backend", "ServiceBackend", "ServiceError", "ServiceStatus"]