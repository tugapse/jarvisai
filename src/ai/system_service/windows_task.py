"""
Windows: a Task Scheduler task named ``JARVIS`` that runs as the current user at logon.

No admin needed, and the server sees the user's own AI folder, model cache and environment (a
Windows Service would run as LocalSystem). ``--boot`` uses a boot trigger instead, which needs an
elevated prompt (Windows asks for that, not JARVIS).

The task starts ``ai service run``, a supervisor that restarts the server after a crash and writes
``<AI>/system/logs/service.log`` (see ``ai.system_service.runner``).
"""
import os
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Dict, Optional
from xml.sax.saxutils import escape

from ai.system_service import runner as service_runner
from ai.system_service.base import ServiceBackend, ServiceError, ServiceStatus
from ai.system_service.launcher import Launch
from ai.services.locale_service import LocaleService


def _t(key: str, /, **kwargs: object) -> str:
    """
    Translates a key using the LocaleService.

    Args:
        key: The translation key.
        **kwargs: Additional arguments for formatting the translation.

    Returns:
        The translated string.
    """
    return LocaleService.get_instance().get(f"system_service.windows_task.{key}", **kwargs)


TASK = "JARVIS"

_STATUS_SCRIPT = (
    "$ErrorActionPreference='Stop';"
    "try { $t = Get-ScheduledTask -TaskName '%s' } catch { '{}'; exit 0 };"
    "$i = $t | Get-ScheduledTaskInfo;"
    "@{state=[string]$t.State; enabled=[bool]$t.Settings.Enabled;"
    " last_run=[string]$i.LastRunTime; last_result=[int64]$i.LastTaskResult} | ConvertTo-Json -Compress"
) % TASK


def current_user(environ: Optional[Dict[str, str]] = None) -> str:
    """
    Determines the current user's identity based on environment variables or the current user's home directory.

    Args:
        environ: Optional dictionary of environment variables to use. Defaults to os.environ.

    Returns:
        A string representing the user in the format "DOMAIN\USER" or just "USER".
    """
    environ = os.environ if environ is None else environ
    user = environ.get("USERNAME") or os.path.basename(os.path.expanduser("~"))
    domain = environ.get("USERDOMAIN")
    return f"{domain}\\{user}" if domain else user


class WindowsTaskBackend(ServiceBackend):
    """
    Backend implementation for managing JARVIS as a Windows Task Scheduler task.

    This class handles the creation, querying, and control of the scheduled task,
    ensuring it runs under the current user's context without requiring administrative privileges
    for standard logon triggers.
    """
    kind = _t("label.task_scheduler_task")

    def __init__(self, runner=None, root: Optional[str] = None, user: Optional[str] = None):
        """
        Initializes the WindowsTaskBackend.

        Args:
            runner: The service runner instance.
            root: The root directory for the AI service.
            user: The user account under which the task should run. Defaults to the current user.
        """
        super().__init__(runner)
        self.root = service_runner.ai_root(root)
        self.user = user or current_user()

    @property
    def log_path(self) -> str:
        """
        Gets the full path to the service log file managed by the task.

        Returns:
            The absolute path to the log file.
        """
        return os.path.join(service_runner.logs_dir(self.root), service_runner.LOG_NAME)

    def schtasks(self, *args: str, check: bool = True) -> subprocess.CompletedProcess:
        """
        Executes the 'schtasks' command-line utility.

        Args:
            *args: Arguments to pass to schtasks.
            check: If True, raises ServiceError on non-zero return code.

        Returns:
            The CompletedProcess object from the subprocess call.
        """
        return self.run(["schtasks", *args], check=check)

    # --- availability / definition ------------------------------------------------------

    def available(self) -> Optional[str]:
        """
        Checks if the scheduled task is currently defined on the system.

        Returns:
            A string error message if the task is not found, otherwise None.
        """
        try:
            self.schtasks("/Query", "/?", check=False)
        except ServiceError:
            return _t("error.schtasks_not_found")
        return None

    def render(self, launch: Launch, boot: bool = False) -> str:
        """
        Generates the XML definition string for the Windows Task Scheduler task.

        Args:
            launch: The Launch object containing executable and arguments.
            boot: If True, configures the task to run on system boot instead of user logon.

        Returns:
            A string containing the XML definition of the task.
        """
        user = escape(self.user)
        if boot:
            trigger = "<BootTrigger><Enabled>true</Enabled></BootTrigger>"
            logon = "S4U"   # runs whether the user is logged on or not; no password stored
        else:
            trigger = f"<LogonTrigger><Enabled>true</Enabled><UserId>{user}</UserId></LogonTrigger>"
            logon = "InteractiveToken"
        arguments = escape(subprocess.list2cmdline(launch.arguments))
        return f"""<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.2" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <RegistrationInfo>
    <Description>JARVIS Brain Server (standby, no model preloaded). Managed by `ai service`.</Description>
  </RegistrationInfo>
  <Triggers>
    {trigger}
  </Triggers>
  <Principals>
    <Principal id="Author">
      <UserId>{user}</UserId>
      <LogonType>{logon}</LogonType>
      <RunLevel>LeastPrivilege</RunLevel>
    </Principal>
  </Principals>
  <Settings>
    <MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>
    <DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>
    <StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>
    <AllowHardTerminate>true</AllowHardTerminate>
    <StartWhenAvailable>true</StartWhenAvailable>
    <RunOnlyIfNetworkAvailable>false</RunOnlyIfNetworkAvailable>
    <IdleSettings>
      <StopOnIdleEnd>false</StopOnIdleEnd>
      <RestartOnIdle>false</RestartOnIdle>
    </IdleSettings>
    <AllowStartOnDemand>true</AllowStartOnDemand>
    <Enabled>true</Enabled>
    <Hidden>false</Hidden>
    <RunOnlyIfIdle>false</RunOnlyIfIdle>
    <ExecutionTimeLimit>PT0S</ExecutionTimeLimit>
    <Priority>7</Priority>
    <RestartOnFailure>
      <Interval>PT1M</Interval>
      <Count>3</Count>
    </RestartOnFailure>
  </Settings>
  <Actions Context="Author">
    <Exec>
      <Command>{escape(launch.executable)}</Command>
      <Arguments>{arguments}</Arguments>
      <WorkingDirectory>{escape(launch.working_dir)}</WorkingDirectory>
    </Exec>
  </Actions>
</Task>
"""

    # --- lifecycle ----------------------------------------------------------------------

    def install(self, launch: Launch, boot: bool = False) -> str:
        """
        Installs (creates) the scheduled task using the provided XML definition.

        Args:
            launch: The Launch object defining the command to run.
            boot: If True, creates a boot trigger task; otherwise, creates a logon trigger task.

        Returns:
            A status string indicating successful installation.

        Raises:
            ServiceError: If task creation fails, with specific messaging for boot triggers requiring elevation.
        """
        fd, path = tempfile.mkstemp(suffix=".xml", prefix="jarvis-task-")
        os.close(fd)
        try:
            with open(path, "w", encoding="utf-16") as f:
                f.write(self.render(launch, boot))
            try:
                self.schtasks("/Create", "/TN", TASK, "/XML", path, "/F")
            except ServiceError as e:
                if boot:
                    raise ServiceError(f"{e}\n--boot needs an elevated (Administrator) terminal.") from e
                raise
        finally:
            try:
                os.remove(path)
            except OSError:
                pass
        return _t("status.task_scheduler_task", TASK=TASK)

    def uninstall(self) -> None:
        """
        Uninstalls (deletes) the scheduled task and stops it if running.
        """
        self.schtasks("/End", "/TN", TASK, check=False)
        self.schtasks("/Delete", "/TN", TASK, "/F")

    def start(self) -> None:
        """
        Starts the scheduled task immediately.
        """
        self.schtasks("/Run", "/TN", TASK)

    def stop(self) -> None:
        """
        Stops the running scheduled task.
        """
        self.schtasks("/End", "/TN", TASK, check=False)

    def restart(self) -> None:
        """
        Stops the task, waits briefly, and then restarts it.
        """
        self.schtasks("/End", "/TN", TASK, check=False)
        time.sleep(2)   # the job object takes the server down with the supervisor; let the port free up
        self.start()

    def enable(self) -> None:
        """
        Enables the scheduled task and ensures it is running.
        """
        self.schtasks("/Change", "/TN", TASK, "/ENABLE")
        self.start()

    def disable(self) -> None:
        """
        Disables the scheduled task.
        """
        self.schtasks("/End", "/TN", TASK, check=False)
        self.schtasks("/Change", "/TN", TASK, "/DISABLE")

    def status(self) -> ServiceStatus:
        """
        Queries the state of the scheduled task using PowerShell and returns a ServiceStatus object.

        Returns:
            ServiceStatus: An object containing the task's installed status, active state, and details.
        """
        import json
        try:
            result = self.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", _STATUS_SCRIPT],
                              check=False)
            info = json.loads((result.stdout or "").strip() or "{}")
        except (ServiceError, ValueError):
            # No PowerShell: at least tell installed from not installed.
            exists = self.schtasks("/Query", "/TN", TASK, check=False).returncode == 0
            return ServiceStatus(installed=exists, state=_t("error.powershell_unavailable") if exists else _t("status.task_not_installed"),
                                 definition=_t("status.task_scheduler_task", TASK=TASK) if exists else None)
        if not info:
            return ServiceStatus(installed=False)
        state = info.get("state") or "?"
        active = state == "Running"
        details = [("log", self.log_path)]
        if info.get("last_run"):
            details.append((_t("status.last_run"), info["last_run"]))
        if not active and info.get("last_result") not in (None, 0, 267011):   # 267011: never ran
            details.append((_t("status.last_result"), hex(int(info["last_result"]) & 0xFFFFFFFF)))
        supervisor = service_runner.read_state(self.root) if active else {}
        if supervisor.get("restarts"):
            details.append(("restarts", str(supervisor["restarts"])))
        return ServiceStatus(
            installed=True,
            enabled=bool(info.get("enabled", state != "Disabled")),
            active=active,
            state=state,
            pid=supervisor.get("server_pid") if active else None,
            since=supervisor.get("started") if active else None,
            definition=_t("status.task_scheduler_task", TASK=TASK),
            details=details,
        )

    def logs(self, lines: int = 100, follow: bool = False) -> int:
        """
        Reads and prints the contents of the service log file.

        Args:
            lines: The maximum number of lines to display if not following.
            follow: If True, streams the log in real-time.

        Returns:
            0 if the log is read successfully, or 0 if following (to allow for continuous output).
        """
        path = Path(self.log_path)
        if not path.is_file():
            print(_t("status.no_log_yet", path=path))
            return 0
        with open(path, encoding="utf-8", errors="replace") as f:
            for line in f.readlines()[-lines:]:
                print(line, end="")
            if not follow:
                return 0
            try:
                while True:
                    line = f.readline()
                    if line:
                        print(line, end="", flush=True)
                    else:
                        time.sleep(0.5)
            except KeyboardInterrupt:
                return 0