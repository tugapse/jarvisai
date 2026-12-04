"""``ai voice``: options, settings and the listen → chat loop (jarvis-wake faked)."""
import types

import pytest

from ai.cli import parse_args
from ai.config import ProgramSetting
from ai.modules.voice import voice_input
from ai.modules.voice.voice_input import VoiceLoop, VoiceSettings


def parse(*argv):
    return parse_args(list(argv), warn=False)[1]


def test_voice_command_loads_the_tts_module():
    args = parse("voice")
    assert args.voice_mode is True
    assert args.modules == ["voice"]


def test_voice_options():
    args = parse("voice", "--no-tts", "--language", "auto", "--threshold", "0.6", "--follow-up", "0",
                 "--url", "http://pc:8178", "--no-beep", "-md", "gemma.json")
    assert args.modules == []
    assert (args.voice_language, args.voice_threshold, args.voice_follow_up) == ("auto", 0.6, 0.0)
    assert (args.voice_url, args.voice_no_beep, args.model) == ("http://pc:8178", True, "gemma.json")


def test_other_commands_are_not_voice():
    assert parse().voice_mode is False
    assert parse("agent", "-m", "x").voice_mode is False


class FakeConfig(dict):
    def get(self, key, default=None):
        return super().get(str(key), default)


def test_settings_defaults_then_config_then_options():
    s = VoiceSettings.from_config(FakeConfig())
    assert (s.url, s.language, s.threshold, s.follow_up, s.beep, s.target) == \
        ("http://127.0.0.1:8178", "pt", 0.5, 8.0, True, "chat")
    assert s.prompt  # a short Whisper hint by default

    config = FakeConfig({str(ProgramSetting.VOICE_INPUT_URL): "http://pi:8178",
                         str(ProgramSetting.VOICE_INPUT_PROMPT): "",
                         str(ProgramSetting.WAKE_BEEP): "false",
                         str(ProgramSetting.WAKE_FOLLOW_UP_SECONDS): 0,
                         str(ProgramSetting.WAKE_TARGET): "router"})
    s = VoiceSettings.from_config(config, parse("voice", "--language", "en"))
    assert (s.url, s.prompt, s.beep, s.follow_up, s.language) == ("http://pi:8178", None, False, 0.0, "en")
    assert s.target == "chat"  # the router isn't there yet


class SttError(Exception):
    pass


class FakeStt:
    def __init__(self, *a, **k):
        pass

    def health(self):
        return {"status": "ok", "device": "cpu"}


class FakeListener:
    """Returns scripted utterances; records the follow-up asked for each wait()."""

    def __init__(self, script, chat):
        self.script, self.chat, self.follow_ups = list(script), chat, []

    def __call__(self, **kwargs):
        return self

    def start(self):
        return self

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        pass

    def wait(self, follow_up=0.0):
        self.follow_ups.append(follow_up)
        if not self.script:
            self.chat.terminate = True
            return None
        item = self.script.pop(0)
        if isinstance(item, Exception):
            raise item
        return None if item is None else types.SimpleNamespace(text=item)


class FakeChat:
    def __init__(self):
        self.terminate = False
        self.sent = []

    def send_chat(self, text):
        self.sent.append(text)


def make_loop(monkeypatch, script, follow_up=8.0):
    chat = FakeChat()
    listener = FakeListener(script, chat)
    monkeypatch.setattr(voice_input, "_import_wake", lambda: (listener, FakeStt, SttError))
    loop = VoiceLoop(VoiceSettings(follow_up=follow_up), out=lambda text: None)
    return loop, listener, chat


def test_loop_sends_utterances_and_opens_a_follow_up_window(monkeypatch):
    loop, listener, chat = make_loop(monkeypatch, ["que horas são?", "e amanhã?", None, "olá"])
    loop(chat)
    assert chat.sent == ["que horas são?", "e amanhã?", "olá"]
    # first wait needs the wake word; after each answer, a follow-up window; after silence, wake again
    assert listener.follow_ups == [0.0, 8.0, 8.0, 0.0, 8.0]


def test_stt_error_is_reported_and_listening_goes_on(monkeypatch):
    loop, listener, chat = make_loop(monkeypatch, [SttError("HTTP 503"), "olá"])
    loop(chat)
    assert chat.sent == ["olá"]


def test_missing_jarvis_wake_says_how_to_install(monkeypatch):
    def missing():
        raise voice_input.VoiceInputUnavailable("Voice input isn't installed. Run `ai install`")
    monkeypatch.setattr(voice_input, "_import_wake", missing)
    with pytest.raises(voice_input.VoiceInputUnavailable, match="ai install"):
        VoiceLoop(VoiceSettings())
