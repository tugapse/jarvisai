"""``ai voice``: options, settings and the listen → chat loop (jarvis-wake faked)."""
import types

import pytest

from ai.cli import parse_args
from ai.config import ProgramSetting
from ai.modules.voice import voice_input
from ai.modules.voice.voice_input import (ROUTER_PROMPT, ROUTER_SESSION, Router, VoiceLoop, VoiceSettings,
                                          parse_route, prefixed_route)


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
                         str(ProgramSetting.WAKE_TARGET): "Router"})
    s = VoiceSettings.from_config(config, parse("voice", "--language", "en"))
    assert (s.url, s.prompt, s.beep, s.follow_up, s.language) == ("http://pi:8178", None, False, 0.0, "en")
    assert s.target == "router"
    assert VoiceSettings.from_config(config, parse("voice", "--target", "chat")).target == "chat"
    assert VoiceSettings.from_config(FakeConfig({str(ProgramSetting.WAKE_TARGET): "pipeline"})).target == "chat"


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


# --- router -------------------------------------------------------------------------------------

@pytest.mark.parametrize("text, expected", [
    ("Agente, cria um ficheiro notas.txt", ("agent", "cria um ficheiro notas.txt")),
    ("agente: abre o terminal", ("agent", "abre o terminal")),
    ("Jarvis, agente, procura o README", ("agent", "procura o README")),
    ("Conversa, o que achas de Python?", ("chat", "o que achas de Python?")),
    ("agente", None),                   # nothing after the routing word
    ("O agente secreto é quem?", None),  # not the first word
    ("abre o terminal", None),
    ("", None),
])
def test_prefixed_route(text, expected):
    assert prefixed_route(text) == expected


@pytest.mark.parametrize("reply, route", [
    ("agent", "agent"), ("Agent.", "agent"), (" chat\n", "chat"), ("agente", "agent"),
    ("<think>maybe agent?</think>chat", "chat"), ("<think>long thinking cut off", "chat"),
    ("", "chat"), ("no idea", "chat"),
])
def test_parse_route(reply, route):
    assert parse_route(reply) == route


class FakeLLM:
    def __init__(self, reply="agent", fail=False):
        self.reply, self.fail, self.calls = reply, fail, []
        self.system_prompt, self.intercept_tools, self.session_id = "chat prompt", True, "cli-session"

    def chat(self, messages, stream=True, **kwargs):
        self.calls.append((messages, stream, self.system_prompt, self.intercept_tools, self.session_id))
        if self.fail:
            raise ConnectionError("server down")
        return self.reply


def test_router_asks_the_model_and_puts_its_state_back():
    llm = FakeLLM(reply={"choices": [{"message": {"content": "agent"}}]})
    assert Router(lambda: llm).choose("abre o terminal") == ("agent", "abre o terminal")
    messages, stream, prompt, intercept, session = llm.calls[0]
    assert stream is False and messages[0]["content"] == ROUTER_PROMPT and messages[1]["content"] == "abre o terminal"
    assert (prompt, intercept, session) == (ROUTER_PROMPT, False, ROUTER_SESSION)
    assert (llm.system_prompt, llm.intercept_tools, llm.session_id) == ("chat prompt", True, "cli-session")


def test_router_prefix_skips_the_model_and_failures_mean_chat():
    llm = FakeLLM()
    assert Router(llm).choose("conversa, abre o terminal") == ("chat", "abre o terminal")
    assert llm.calls == []
    failing = FakeLLM(fail=True)
    assert Router(failing).choose("abre o terminal") == ("chat", "abre o terminal")
    assert failing.system_prompt == "chat prompt"


class FakeRouter:
    def __init__(self, routes):
        self.routes, self.asked = list(routes), []

    def choose(self, text):
        self.asked.append(text)
        return self.routes.pop(0), text


def make_router_loop(monkeypatch, script, routes, agent_reasons):
    chat = FakeChat()
    listener = FakeListener(script, chat)
    monkeypatch.setattr(voice_input, "_import_wake", lambda: (listener, FakeStt, SttError))
    runs, reasons = [], list(agent_reasons)

    def run_agent(text, resume=False):
        runs.append((text, resume))
        return reasons.pop(0)

    router = FakeRouter(routes)
    loop = VoiceLoop(VoiceSettings(target="router"), out=lambda text: None, router=router, run_agent=run_agent)
    return loop, chat, router, runs


def test_router_sends_each_request_where_it_picks(monkeypatch):
    loop, chat, router, runs = make_router_loop(
        monkeypatch, ["olá", "abre o terminal", "e tu?"], ["chat", "agent", "chat"], ["done"])
    loop(chat)
    assert chat.sent == ["olá", "e tu?"]
    assert runs == [("abre o terminal", False)]


def test_agent_question_takes_the_next_answer_without_the_router(monkeypatch):
    loop, chat, router, runs = make_router_loop(
        monkeypatch, ["cria um ficheiro", "notas.txt", None, "outro"], ["agent", "agent"],
        ["awaiting_user", "done", "done"])
    loop(chat)
    assert runs == [("cria um ficheiro", False), ("notas.txt", True), ("outro", False)]
    assert router.asked == ["cria um ficheiro", "outro"]


def test_unanswered_agent_question_is_dropped_after_silence(monkeypatch):
    loop, chat, router, runs = make_router_loop(
        monkeypatch, ["cria um ficheiro", None, "olá"], ["agent", "chat"], ["awaiting_user"])
    loop(chat)
    assert chat.sent == ["olá"] and router.asked == ["cria um ficheiro", "olá"]


def test_chat_target_never_asks_the_model_but_honours_the_agent_word(monkeypatch):
    loop, listener, chat = make_loop(monkeypatch, ["agente, abre o terminal", "olá", "conversa, e tu?"])
    loop.router = types.SimpleNamespace(choose=lambda text: pytest.fail("the chat target must not ask the model"))
    runs = []
    loop.run_agent = lambda text, resume=False: runs.append((text, resume)) or "done"
    loop(chat)
    assert runs == [("abre o terminal", False)]
    assert chat.sent == ["olá", "e tu?"]
