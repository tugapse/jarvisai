"""ai.system_service: the launch command, the systemd unit, the Windows task and their commands."""
import subprocess
import xml.etree.ElementTree as ET

import pytest

from ai.system_service import ServiceError, get_backend
from ai.system_service import launcher
from ai.system_service.launcher import Launch, service_launch
from ai.system_service.systemd import SystemdUserBackend, parse_show, quote
from ai.system_service.windows_task import TASK, WindowsTaskBackend


class FakeRunner:
    """Records commands; answers from a {first-args-tuple: (code, stdout)} table."""

    def __init__(self, answers=None):
        self.calls = []
        self.answers = answers or {}

    def __call__(self, command, **kwargs):
        self.calls.append(command)
        for prefix, (code, out) in self.answers.items():
            if tuple(command[:len(prefix)]) == prefix:
                return subprocess.CompletedProcess(command, code, out, "boom" if code else "")
        return subprocess.CompletedProcess(command, 0, "", "")


def launch(**kw):
    values = dict(executable="/opt/jarvis/.venv/bin/python3",
                  arguments=["-X", "faulthandler", "/opt/jarvis/src/ai/main.py", "service", "run"],
                  working_dir="/home/me", environment={"PATH": "/usr/bin"})
    values.update(kw)
    return Launch(**values)


# --- launcher -----------------------------------------------------------------------

def test_the_service_runs_service_run_and_never_preloads_a_model():
    run = service_launch(environ={})
    assert run.arguments[-2:] == ["service", "run"]
    assert "--model" not in run.command and "-md" not in run.command
    assert run.arguments[run.arguments.index("faulthandler") + 1].endswith("main.py")


def test_the_supervised_command_is_a_plain_server():
    command = launcher.server_command(platform="linux")
    assert command[-1] == "server" and "--model" not in command


def test_the_ai_folder_is_pinned_only_when_set(tmp_path):
    assert "--root" not in service_launch(environ={}).arguments
    run = service_launch(environ={"AI_ASSISTANT_DIRECTORY": str(tmp_path)})
    assert run.arguments[-2:] == ["--root", str(tmp_path)] and run.root == str(tmp_path)


def test_paths_are_copied_and_credentials_are_not():
    run = service_launch(environ={"PATH": "/x/bin", "HF_HOME": "/hf", "GEMINI_API_KEY": "secret"})
    assert run.environment == {"PATH": "/x/bin", "HF_HOME": "/hf"}
    assert launcher.missing_env_vars({"GEMINI_API_KEY": "secret", "PATH": "/x"}) == ["GEMINI_API_KEY"]


def test_frozen_exe_runs_itself(monkeypatch):
    monkeypatch.setattr(launcher.sys, "frozen", True, raising=False)
    monkeypatch.setattr(launcher.sys, "executable", r"C:\Jarvis\ai.exe")
    assert service_launch(environ={}, platform="win32").command == [r"C:\Jarvis\ai.exe", "service", "run"]


def test_backend_per_platform():
    assert isinstance(get_backend(platform="linux"), SystemdUserBackend)
    assert isinstance(get_backend(platform="win32"), WindowsTaskBackend)
    with pytest.raises(ServiceError):
        get_backend(platform="darwin")


# --- systemd ------------------------------------------------------------------------

def test_quote_escapes_systemd_specials():
    assert quote('a b"c\\d%e$f') == '"a b\\"c\\\\d%%e$$f"'


def test_unit_file(tmp_path):
    unit = SystemdUserBackend(runner=FakeRunner(), directory=tmp_path, user="me").render(
        launch(working_dir="/home/me/100% dir"))
    assert ('ExecStart="/opt/jarvis/.venv/bin/python3" "-X" "faulthandler" '
            '"/opt/jarvis/src/ai/main.py" "service" "run"') in unit
    assert "WorkingDirectory=/home/me/100%% dir" in unit
    assert 'Environment="PATH=/usr/bin"' in unit and 'Environment="TQDM_DISABLE=1"' in unit
    assert "Restart=on-failure" in unit and "WantedBy=default.target" in unit


def test_install_writes_the_unit_and_enables_it(tmp_path):
    runner = FakeRunner()
    backend = SystemdUserBackend(runner=runner, directory=tmp_path, user="me")
    backend.install(launch())
    assert (tmp_path / "jarvis.service").is_file()
    assert runner.calls == [["systemctl", "--user", "daemon-reload"],
                            ["systemctl", "--user", "enable", "jarvis.service"]]


def test_install_at_boot_turns_on_lingering(tmp_path):
    runner = FakeRunner()
    SystemdUserBackend(runner=runner, directory=tmp_path, user="me").install(launch(), boot=True)
    assert runner.calls[-1] == ["loginctl", "enable-linger", "me"]


def test_disable_stops_and_uninstall_removes(tmp_path):
    runner = FakeRunner()
    backend = SystemdUserBackend(runner=runner, directory=tmp_path, user="me")
    backend.install(launch())
    backend.disable()
    assert runner.calls[-1] == ["systemctl", "--user", "disable", "--now", "jarvis.service"]
    backend.uninstall()
    assert not (tmp_path / "jarvis.service").exists()
    assert ["systemctl", "--user", "daemon-reload"] in runner.calls


def test_a_failing_command_raises_service_error(tmp_path):
    runner = FakeRunner({("systemctl", "--user", "start"): (5, "")})
    with pytest.raises(ServiceError, match="boom"):
        SystemdUserBackend(runner=runner, directory=tmp_path, user="me").start()


def test_status_running(tmp_path):
    show = ("LoadState=loaded\nActiveState=active\nSubState=running\nMainPID=4242\n"
            "ActiveEnterTimestamp=Mon 2026-11-30 10:00:00 WET\nUnitFileState=enabled\n"
            "FragmentPath=/u/jarvis.service\nNRestarts=2\nResult=success\n")
    runner = FakeRunner({("systemctl", "--user", "show"): (0, show), ("loginctl",): (0, "no\n")})
    status = SystemdUserBackend(runner=runner, directory=tmp_path, user="me").status()
    assert (status.installed, status.enabled, status.active, status.pid) == (True, True, True, 4242)
    assert status.state == "active (running)" and ("restarts", "2") in status.details


def test_status_not_installed(tmp_path):
    runner = FakeRunner({("systemctl", "--user", "show"): (0, "LoadState=not-found\nActiveState=inactive\n")})
    assert not SystemdUserBackend(runner=runner, directory=tmp_path, user="me").status().installed


def test_unavailable_without_a_user_manager(tmp_path):
    runner = FakeRunner({("systemctl", "--user", "show-environment"): (1, "")})
    assert "isn't reachable" in SystemdUserBackend(runner=runner, directory=tmp_path, user="me").available()


def test_parse_show():
    assert parse_show("A=1\nB=x=y\n\n") == {"A": "1", "B": "x=y"}


# --- Windows task -------------------------------------------------------------------

NS = {"t": "http://schemas.microsoft.com/windows/2004/02/mit/task"}


def win_launch():
    return Launch(executable=r"C:\Py & Co\pythonw.exe",
                  arguments=["-X", "faulthandler", r"C:\Jarvis Src\ai\main.py", "service", "run"],
                  working_dir=r"C:\Users\me")


def test_task_xml_runs_as_the_user_at_logon(tmp_path):
    xml = WindowsTaskBackend(runner=FakeRunner(), root=str(tmp_path), user=r"PC\me").render(win_launch())
    task = ET.fromstring(xml.split("\n", 1)[1])
    assert task.find("t:Triggers/t:LogonTrigger/t:UserId", NS).text == r"PC\me"
    assert task.find("t:Principals/t:Principal/t:LogonType", NS).text == "InteractiveToken"
    assert task.find("t:Settings/t:ExecutionTimeLimit", NS).text == "PT0S"
    assert task.find("t:Actions/t:Exec/t:Command", NS).text == r"C:\Py & Co\pythonw.exe"
    assert task.find("t:Actions/t:Exec/t:Arguments", NS).text == \
        r'-X faulthandler "C:\Jarvis Src\ai\main.py" service run'


def test_task_xml_at_boot(tmp_path):
    xml = WindowsTaskBackend(runner=FakeRunner(), root=str(tmp_path), user="me").render(win_launch(), boot=True)
    task = ET.fromstring(xml.split("\n", 1)[1])
    assert task.find("t:Triggers/t:BootTrigger", NS) is not None
    assert task.find("t:Principals/t:Principal/t:LogonType", NS).text == "S4U"


def test_task_commands(tmp_path):
    runner = FakeRunner()
    backend = WindowsTaskBackend(runner=runner, root=str(tmp_path), user="me")
    backend.install(win_launch())
    assert runner.calls[0][:5] == ["schtasks", "/Create", "/TN", TASK, "/XML"] and runner.calls[0][-1] == "/F"
    backend.start()
    backend.disable()
    backend.enable()
    backend.uninstall()
    assert runner.calls[1:] == [
        ["schtasks", "/Run", "/TN", TASK],
        ["schtasks", "/End", "/TN", TASK], ["schtasks", "/Change", "/TN", TASK, "/DISABLE"],
        ["schtasks", "/Change", "/TN", TASK, "/ENABLE"], ["schtasks", "/Run", "/TN", TASK],
        ["schtasks", "/End", "/TN", TASK], ["schtasks", "/Delete", "/TN", TASK, "/F"],
    ]


def test_task_status(tmp_path):
    out = '{"state":"Running","enabled":true,"last_run":"30/11/2026 10:00:00","last_result":267009}'
    runner = FakeRunner({("powershell",): (0, out)})
    status = WindowsTaskBackend(runner=runner, root=str(tmp_path), user="me").status()
    assert (status.installed, status.enabled, status.active, status.state) == (True, True, True, "Running")


def test_task_status_not_installed(tmp_path):
    runner = FakeRunner({("powershell",): (0, "{}")})
    assert not WindowsTaskBackend(runner=runner, root=str(tmp_path), user="me").status().installed


def test_task_logs_tail(tmp_path, capsys):
    logs = tmp_path / "system" / "logs"
    logs.mkdir(parents=True)
    (logs / "service.log").write_text("".join(f"line {i}\n" for i in range(10)), encoding="utf-8")
    WindowsTaskBackend(runner=FakeRunner(), root=str(tmp_path), user="me").logs(lines=3)
    assert capsys.readouterr().out == "line 7\nline 8\nline 9\n"
