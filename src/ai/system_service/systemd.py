"""
Linux: a systemd **user** service, ``~/.config/systemd/user/jarvis.service``.

No root needed. It starts with the user's session; ``--boot`` turns on lingering
(``loginctl enable-linger``) so it starts at boot, before anyone logs in. systemd restarts it after
a crash (``Restart=on-failure``; a clean stop exits 0) and keeps its output in the journal.
"""
import getpass
import os
import subprocess
from pathlib import Path
from typing import Dict, List, Optional

from ai.system_service.base import ServiceBackend, ServiceError, ServiceStatus
from ai.system_service.launcher import Launch, RUNTIME_ENV
from ai.services.locale_service import LocaleService


def _t(key: str, /, **kwargs: object) -> str:
    return LocaleService.get_instance().get(f"system_service.systemd.{key}", **kwargs)


UNIT = "jarvis.service"


def unit_dir(environ: Optional[Dict[str, str]] = None) -> Path:
    environ = os.environ if environ is None else environ
    config = environ.get("XDG_CONFIG_HOME") or os.path.join(os.path.expanduser("~"), ".config")
    return Path(config) / "systemd" / "user"


def quote(value: str) -> str:
    """One systemd word: double-quoted, with ``\\``, ``"``, ``%`` (specifiers) and ``$`` escaped."""
    escaped = value.replace("\\", "\\\\").replace('"', '\\"').replace("%", "%%").replace("$", "$$")
    return f'"{escaped}"'


def quote_env(key: str, value: str) -> str:
    """An ``Environment=`` assignment (no ``$`` expansion there, so ``$`` stays as it is)."""
    escaped = value.replace("\\", "\\\\").replace('"', '\\"').replace("%", "%%")
    return f'"{key}={escaped}"'


def parse_show(text: str) -> Dict[str, str]:
    values = {}
    for line in text.splitlines():
        if "=" in line:
            key, value = line.split("=", 1)
            values[key.strip()] = value.strip()
    return values


class SystemdUserBackend(ServiceBackend):
    kind = "systemd user service"

    def __init__(self, runner=None, directory: Optional[Path] = None, user: Optional[str] = None):
        super().__init__(runner)
        self.directory = Path(directory) if directory else unit_dir()
        self.user = user or getpass.getuser()

    @property
    def unit_path(self) -> Path:
        return self.directory / UNIT

    def systemctl(self, *args: str, check: bool = True) -> subprocess.CompletedProcess:
        return self.run(["systemctl", "--user", *args], check=check)

    # --- availability / definition ------------------------------------------------------

    def available(self) -> Optional[str]:
        try:
            result = self.run(["systemctl", "--user", "show-environment"], check=False)
        except ServiceError:
            return _t("error.systemctl_not_found")
        if result.returncode != 0:
            return (_t("error.systemd_manager_unreachable", result=(result.stderr or '').strip() or 'no user session bus'))
        return None

    def render(self, launch: Launch, boot: bool = False) -> str:
        env = {**launch.environment, **{k: v for k, v in RUNTIME_ENV.items() if k != "JARVIS_SERVICE"}}
        lines = [
            _t("help.service_install_note"),
            "[Unit]",
            _t("help.service_description"),
            "After=network-online.target",
            "",
            "[Service]",
            "Type=simple",
            f"ExecStart={' '.join(quote(part) for part in launch.command)}",
            f"WorkingDirectory={launch.working_dir.replace('%', '%%')}",  # a bare path: no quotes here
            *[f"Environment={quote_env(key, value)}" for key, value in sorted(env.items())],
            "Restart=on-failure",
            "RestartSec=3",
            "TimeoutStopSec=30",
            "",
            "[Install]",
            "WantedBy=default.target",
            "",
        ]
        return "\n".join(lines)

    # --- lifecycle ----------------------------------------------------------------------

    def install(self, launch: Launch, boot: bool = False) -> str:
        self.directory.mkdir(parents=True, exist_ok=True)
        self.unit_path.write_text(self.render(launch, boot), encoding="utf-8")
        self.systemctl("daemon-reload")
        self.systemctl("enable", UNIT)
        if boot:
            self.run(["loginctl", "enable-linger", self.user])
        return str(self.unit_path)

    def uninstall(self) -> None:
        self.systemctl("disable", "--now", UNIT, check=False)
        try:
            self.unit_path.unlink()
        except FileNotFoundError:
            pass
        self.systemctl("daemon-reload", check=False)
        self.systemctl("reset-failed", UNIT, check=False)

    def start(self) -> None:
        self.systemctl("start", UNIT)

    def stop(self) -> None:
        self.systemctl("stop", UNIT)

    def restart(self) -> None:
        self.systemctl("restart", UNIT)

    def enable(self) -> None:
        self.systemctl("enable", "--now", UNIT)

    def disable(self) -> None:
        self.systemctl("disable", "--now", UNIT)

    def linger(self) -> Optional[bool]:
        try:
            result = self.run(["loginctl", "show-user", self.user, "-p", "Linger", "--value"], check=False)
        except ServiceError:
            return None
        value = (result.stdout or "").strip()
        return {"yes": True, "no": False}.get(value)

    def status(self) -> ServiceStatus:
        result = self.systemctl("show", UNIT, "-p", "LoadState", "-p", "ActiveState", "-p", "SubState",
                                "-p", "MainPID", "-p", "ActiveEnterTimestamp", "-p", "UnitFileState",
                                "-p", "FragmentPath", "-p", "NRestarts", "-p", "Result", check=False)
        info = parse_show(result.stdout or "")
        installed = info.get("LoadState") == "loaded" or self.unit_path.is_file()
        if not installed:
            return ServiceStatus(installed=False)
        pid = int(info.get("MainPID") or 0) or None
        active = info.get("ActiveState") == "active"
        details = []
        if info.get("NRestarts") not in (None, "", "0"):
            details.append(("restarts", info["NRestarts"]))
        if info.get("Result") not in (None, "", "success"):
            details.append(("last result", info["Result"]))
        linger = self.linger()
        if linger is not None:
            details.append(("at boot", "yes (lingering)" if linger else "no (starts at login; --boot for boot)"))
        return ServiceStatus(
            installed=True,
            enabled=info.get("UnitFileState") in ("enabled", "enabled-runtime", "linked", "linked-runtime"),
            active=active,
            state=f"{info.get('ActiveState', '?')} ({info.get('SubState', '?')})",
            pid=pid if active else None,
            since=info.get("ActiveEnterTimestamp") or None if active else None,
            definition=info.get("FragmentPath") or str(self.unit_path),
            details=details,
        )

    def logs(self, lines: int = 100, follow: bool = False) -> int:
        command: List[str] = ["journalctl", "--user", "-u", UNIT, "-n", str(lines), "--no-pager"]
        if follow:
            command.append("-f")
        try:
            return subprocess.call(command)
        except FileNotFoundError:
            raise ServiceError(_t("error.journalctl_not_found"))
        except KeyboardInterrupt:
            return 0
