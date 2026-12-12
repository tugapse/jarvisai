"""``ai models status|load|unload``: what the CLI prints for a server with several models loaded."""

from types import SimpleNamespace

import pytest

from ai.cli import models


class Control:
    endpoint = "http://127.0.0.1:9999"
    server = {"pid": "100"}

    def __init__(self, health=None, result=None):
        self.health, self.result, self.unloaded = health or {}, result or {}, []

    def status(self):
        return dict(self.health, activity="idle (big, small)")

    def load(self, model, on_busy):
        return self.result

    def unload(self, model=None):
        self.unloaded.append(model)
        return self.result


def plain(lines):
    import re
    return re.sub(r"\x1b\[[0-9;]*m", "", "\n".join(lines))


def test_status_lists_every_loaded_model_and_the_limit():
    lines = []
    control = Control({"loaded": True, "model": "big", "models": ["big", "small"], "max_loaded_models": 2})
    models._print_status(control, lines.append)
    text = plain(lines)
    assert "models    big, small" in text and "up to 2 at once" in text


def test_status_of_an_older_server_shows_its_one_model():
    lines = []
    models._print_status(Control({"loaded": True, "model": "small"}), lines.append)
    assert "models    small" in plain(lines)


def test_status_without_models():
    lines = []
    models._print_status(Control({"loaded": False, "model": "JARVIS", "models": [], "max_loaded_models": 0}),
                         lines.append)
    text = plain(lines)
    assert "(none loaded)" in text and "as many as fit" in text


def run(monkeypatch, control, **args):
    printed = []
    monkeypatch.setattr("ai.services.server_control.ServerControl.find", classmethod(lambda cls, target=None: control))
    monkeypatch.setattr("ai.functions.out", lambda msg="", *a, **k: printed.append(str(msg)))
    namespace = SimpleNamespace(**dict(models.DEFAULTS, **args))
    with pytest.raises(SystemExit):
        models.server_command(None, namespace, None)
    return plain(printed)


def test_load_says_what_was_unloaded_to_make_room(monkeypatch):
    control = Control(result={"model": "third", "previous": "big", "models": ["third", "big"], "evicted": ["small"]})
    assert "unloaded small to make room" in run(monkeypatch, control, load_model="third")


def test_load_beside_others_says_nothing_was_swapped(monkeypatch):
    control = Control(result={"model": "big", "previous": "small", "models": ["big", "small"], "evicted": []})
    text = run(monkeypatch, control, load_model="big")
    assert "big is loaded." in text and "was small" not in text


def test_unload_one_model(monkeypatch):
    control = Control(result={"model": "small", "models": ["big"]})
    run(monkeypatch, control, unload_model=True, unload_target="small")
    assert control.unloaded == ["small"]
