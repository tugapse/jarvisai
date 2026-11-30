"""ai.system_service.runner: the service environment and the Windows supervisor."""
import argparse
import os

from ai.system_service import runner


def test_env_file(tmp_path):
    path = tmp_path / "service.env"
    path.write_text('# keys\nGEMINI_API_KEY="abc"\nexport HF_TOKEN=\'x=y\'\n\nbad line\nEMPTY=\n', encoding="utf-8")
    assert runner.read_env_file(str(path)) == {"GEMINI_API_KEY": "abc", "HF_TOKEN": "x=y", "EMPTY": ""}
    assert runner.read_env_file(str(tmp_path / "missing")) == {}


def test_prepare_sets_the_service_environment(tmp_path, monkeypatch):
    monkeypatch.setattr(runner.sys, "platform", "linux")
    config = tmp_path / "user" / "config"
    config.mkdir(parents=True)
    (config / "service.env").write_text("GEMINI_API_KEY=k\n", encoding="utf-8")
    env = {}
    runner.prepare(argparse.Namespace(service_root=str(tmp_path)), environ=env)
    assert env["AI_ASSISTANT_DIRECTORY"] == str(tmp_path)
    assert env["GEMINI_API_KEY"] == "k" and env["TQDM_DISABLE"] == "1" and env["JARVIS_SERVICE"] == "1"


def test_root_defaults_like_the_config():
    assert runner.ai_root(environ={}) == os.path.join(os.path.expanduser("~"), "Ai")
    assert runner.ai_root(environ={"AI_ASSISTANT_DIRECTORY": "/srv/ai"}) == os.path.abspath("/srv/ai")


def test_rotate_log(tmp_path):
    log = tmp_path / "service.log"
    log.write_text("x" * 20)
    runner.rotate_log(str(log), max_bytes=10)
    assert not log.exists() and (tmp_path / "service.log.1").read_text() == "x" * 20


def test_should_give_up_only_after_many_recent_crashes():
    assert not runner.should_give_up([0, 1, 2, 3], now=10)
    assert runner.should_give_up([0, 1, 2, 3, 4], now=10)
    assert not runner.should_give_up([0, 1, 2, 3, 4], now=10 + runner.CRASH_WINDOW)


class FakeProcess:
    def __init__(self, code):
        self.code, self.pid = code, 1000

    def wait(self):
        return self.code


def fake_popen(codes, seen):
    def popen(command, **kwargs):
        seen.append(command)
        kwargs["stdout"].write("server output\n")
        return FakeProcess(codes.pop(0))
    return popen


def test_supervisor_restarts_after_a_crash_and_ends_on_a_clean_stop(tmp_path):
    seen, sleeps = [], []
    code = runner.supervise(str(tmp_path), command=["ai", "server"], popen=fake_popen([1, 0], seen),
                            sleep=sleeps.append)
    assert code == 0 and len(seen) == 2 and sleeps == [runner.RESTART_DELAY]
    log = (tmp_path / "system" / "logs" / "service.log").read_text()
    assert "restarting" in log and "stopped cleanly" in log
    assert runner.read_state(str(tmp_path))["server_pid"] is None


def test_supervisor_gives_up_when_it_keeps_crashing(tmp_path):
    seen = []
    code = runner.supervise(str(tmp_path), command=["ai", "server"],
                            popen=fake_popen([3] * runner.MAX_CRASHES, seen), sleep=lambda s: None,
                            clock=lambda: 100.0)
    assert code == 3 and len(seen) == runner.MAX_CRASHES
    assert "giving up" in (tmp_path / "system" / "logs" / "service.log").read_text()
