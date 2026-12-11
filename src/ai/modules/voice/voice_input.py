"""
Voice input for ``ai voice``: "hey jarvis" → what you say → the chat → the answer, spoken.

The wake word, the microphone and the end-of-speech detection come from the ``jarvis-wake``
package (light: onnxruntime, sounddevice, numpy). The transcription is done by a ``jarvis-stt``
service reached over HTTP (VOICE_INPUT_URL), so JARVIS itself carries no Whisper/CUDA.
"""
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional

import ai.functions as func
from ai.color import Color
from ai.config import ProgramConfig, ProgramSetting
from ai.services.locale_service import LocaleService


def _t(key: str, /, **kwargs: object) -> str:
    return LocaleService.get_instance().get(f"modules.voice.voice_input.{key}", **kwargs)


DEFAULT_URL = "http://127.0.0.1:8178"
DEFAULT_LANGUAGE = "pt"
DEFAULT_PROMPT = "Jarvis, abre o terminal."
DEFAULT_WAKE_MODEL = "hey_jarvis_v0.1"
DEFAULT_THRESHOLD = 0.5
DEFAULT_FOLLOW_UP = 8.0
TARGETS = ("chat", "router")  # router: rules, then the model, pick the chat or the agent
ROUTER_SESSION = "voice-router"  # the JARVIS server keeps the router's calls out of the chat's session

# "agente, cria um ficheiro…" goes straight to the agent, "conversa, …" to the chat (word, then the rest)
_PREFIXES = {"agente": "agent", "agent": "agent", "conversa": "chat", "chat": "chat"}
_PREFIX_RE = re.compile(r"^\s*(?:(?:hey|ei|olá|ola)?\s*,?\s*jarvis\s*[,.!]?\s*)?(\w+)\s*[,.:!]?\s*(.*)$",
                        re.IGNORECASE | re.DOTALL)
ROUTER_PROMPT = (
    "/no_think You route voice requests for an assistant. Reply with exactly one word.\n"
    "agent: the user wants something done on the computer or looked up: open, create, edit, run, "
    "search files or the web, read a project, change settings.\n"
    "chat: anything else: a question answered from knowledge, conversation, an opinion, a joke.\n"
    "Reply: agent or chat."
)


class VoiceInputUnavailable(RuntimeError):
    """jarvis-wake isn't installed or the jarvis-stt service can't be reached."""


@dataclass
class VoiceSettings:
    url: str = DEFAULT_URL
    token: Optional[str] = None
    language: str = DEFAULT_LANGUAGE
    prompt: Optional[str] = DEFAULT_PROMPT
    wake_model: str = DEFAULT_WAKE_MODEL
    threshold: float = DEFAULT_THRESHOLD
    follow_up: float = DEFAULT_FOLLOW_UP
    beep: bool = True
    target: str = "chat"
    device: Optional[str] = None
    audio_file: Optional[str] = None  # testing: recorded audio instead of the microphone

    @classmethod
    def from_config(cls, config: ProgramConfig, args=None) -> "VoiceSettings":
        """Config keys, then the ``ai voice`` options that were given."""
        def get(key, default, allow_empty=False):
            value = config.get(key)
            if value is None or (value == "" and not allow_empty):
                return default
            return value

        s = cls(
            url=str(get(ProgramSetting.VOICE_INPUT_URL, DEFAULT_URL)),
            token=get(ProgramSetting.VOICE_INPUT_TOKEN, None) or None,
            language=str(get(ProgramSetting.VOICE_INPUT_LANGUAGE, DEFAULT_LANGUAGE)),
            prompt=get(ProgramSetting.VOICE_INPUT_PROMPT, DEFAULT_PROMPT, allow_empty=True) or None,
            wake_model=str(get(ProgramSetting.WAKE_MODEL, DEFAULT_WAKE_MODEL)),
            threshold=float(get(ProgramSetting.WAKE_THRESHOLD, DEFAULT_THRESHOLD)),
            follow_up=float(get(ProgramSetting.WAKE_FOLLOW_UP_SECONDS, DEFAULT_FOLLOW_UP)),
            beep=_as_bool(get(ProgramSetting.WAKE_BEEP, True)),
            target=str(get(ProgramSetting.WAKE_TARGET, "chat")).lower(),
        )
        if args is not None:
            for attr, name in (("url", "voice_url"), ("language", "voice_language"),
                               ("threshold", "voice_threshold"), ("follow_up", "voice_follow_up"),
                               ("device", "voice_device"), ("audio_file", "voice_audio_file"),
                               ("target", "voice_target")):
                value = getattr(args, name, None)
                if value is not None:
                    setattr(s, attr, value)
            if getattr(args, "voice_no_beep", False):
                s.beep = False
        s.target = str(s.target).lower()
        if s.target not in TARGETS:
            func.out(_t("warn.unknown_wake_target", YELLOW=Color.YELLOW, target=s.target, RESET=Color.RESET))
            s.target = "chat"
        return s


def _as_bool(value) -> bool:
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in ("1", "true", "yes", "on")


def _import_wake():
    try:
        from jarvis_wake.listener import WakeListener
        from jarvis_wake.stt import SttClient, SttError
    except ImportError:
        raise VoiceInputUnavailable(
            _t("error.voice_input_unavailable")) from None
    return WakeListener, SttClient, SttError


_STATUS = {
    "listening": _t("status.listening"),
    "recording": _t("status.recording"),
    "no_speech": _t("status.no_speech"),
    "empty": _t("status.empty"),
}


def prefixed_route(text: str) -> Optional[tuple]:
    """("agent" | "chat", the rest) when the request starts with a routing word, else None."""
    m = _PREFIX_RE.match(text or "")
    if not m:
        return None
    route = _PREFIXES.get(m.group(1).lower())
    if not route or not m.group(2).strip():
        return None
    return route, m.group(2).strip()


def _reply_text(reply) -> str:
    """The text of a non-streamed reply: a str, a dict (OpenAI-like or ours) or an iterable of either."""
    if isinstance(reply, str):
        return reply
    if isinstance(reply, dict):
        if isinstance(reply.get("choices"), list) and reply["choices"]:
            choice = reply["choices"][0]
            return str((choice.get("message") or {}).get("content") or choice.get("text") or "")
        msg = reply.get("message")
        if isinstance(msg, dict):
            return str(msg.get("content") or "")
        return str(reply.get("content") or reply.get("response") or reply.get("text") or "")
    if reply is None:
        return ""
    try:
        return "".join(_reply_text(part) for part in reply)
    except TypeError:
        return str(reply)


def parse_route(reply: str) -> str:
    """'agent' or 'chat' from the model's answer (thinking dropped); 'chat' when unclear."""
    text = re.sub(r"<think>.*?(</think>|$)", " ", reply or "", flags=re.DOTALL | re.IGNORECASE).lower()
    m = re.search(r"\b(agent|agente|chat)\b", text)
    return "agent" if m and m.group(1) in ("agent", "agente") else "chat"


class Router:
    """Picks where a spoken request goes: a routing word first, then one short call to the model."""

    def __init__(self, llm):
        self._llm = llm  # the model, or a function that returns it (the program loads it lazily)

    def choose(self, text: str) -> tuple:
        """(route, text to send). Any failure means the chat."""
        forced = prefixed_route(text)
        if forced:
            return forced[0], forced[1]
        try:
            return self.classify(text), text
        except Exception as e:
            func.log(f"Voice router: classification failed ({e}); using the chat.", level="WARNING")
            return "chat", text

    def classify(self, text: str) -> str:
        llm = self._llm() if callable(self._llm) else self._llm
        if llm is None:
            return "chat"
        # The engines keep the system prompt (and the server the session) of the last call:
        # put the chat's back afterwards, and keep the server's chat history clean.
        saved = {name: getattr(llm, name) for name in ("system_prompt", "intercept_tools", "session_id")
                 if hasattr(llm, name)}
        try:
            if "intercept_tools" in saved:
                llm.intercept_tools = False
            if "session_id" in saved:
                llm.session_id = ROUTER_SESSION
            llm.system_prompt = ROUTER_PROMPT
            reply = llm.chat([{"role": "system", "content": ROUTER_PROMPT},
                              {"role": "user", "content": text}], stream=False)
        finally:
            for name, value in saved.items():
                setattr(llm, name, value)
        return parse_route(_reply_text(reply))


class VoiceLoop:
    """Listens, sends each utterance to the chat (or, with the router, the agent), listens again."""

    def __init__(self, settings: VoiceSettings, out: Callable[[str], None] = None,
                 router: Optional[Router] = None, run_agent: Optional[Callable[..., str]] = None):
        self.settings = settings
        self._out = out or (lambda text: func.out(text))
        self.router = router
        self.run_agent = run_agent  # run_agent(text, resume=bool) -> why it stopped
        self.agent_waiting = False  # the agent asked something: the next answer goes back to it
        WakeListener, SttClient, self._SttError = _import_wake()
        self.stt = SttClient(settings.url, settings.language, settings.token, prompt=settings.prompt)
        self._WakeListener = WakeListener

    def check_service(self) -> dict:
        try:
            return self.stt.health()
        except self._SttError as e:
            raise VoiceInputUnavailable(str(e)) from None

    def _status(self, name: str, info: dict) -> None:
        if name == "wake":
            text = _t("status.wake_yes")
        elif name == "transcribing":
            text = _t("status.transcribing")
        elif name == "warmup_failed":
            text = _t("warn.stt_warmup_failed", info=info.get('error'))
        else:
            text = _STATUS.get(name)
        if text:
            self._out(f"{Color.DIM}[ 🎙 ] {text}{Color.RESET}")

    def __call__(self, chat) -> None:
        health = self.check_service()
        s = self.settings
        self._out(_t("status.stt_status_info", DIM=Color.DIM, url=s.url, health=health.get('device', '?'), language=s.language, wake_model=s.wake_model, threshold=s.threshold, RESET=Color.RESET))
        listener = self._WakeListener(stt=self.stt, model=s.wake_model, threshold=s.threshold,
                                      device=s.device, beep=s.beep and not s.audio_file,
                                      on_event=self._status)
        if s.audio_file:
            from jarvis_wake.cli import load_wav
            listener.start_audio(load_wav(Path(s.audio_file)))
        else:
            listener.start()
        follow_up = 0.0
        with listener:
            while not chat.terminate:
                try:
                    utt = listener.wait(follow_up=follow_up)
                except self._SttError as e:
                    self._out(f"{Color.RED}[ ! ] {e}{Color.RESET}")
                    follow_up = 0.0
                    continue
                if utt is None:
                    if s.audio_file and listener.finished:
                        return
                    follow_up = 0.0
                    self.agent_waiting = False  # nobody answered the agent's question
                    continue
                self._out(_t("status.user_utterance", CYAN=Color.CYAN, RESET=Color.RESET, text=utt.text))
                self.dispatch(chat, utt.text)
                follow_up = s.follow_up

    def dispatch(self, chat, text: str) -> None:
        """Hands the text to its target: the chat, or what the router picks (chat or agent).
        On either target a leading "agente, ..." sends the rest to the agent."""
        if self.run_agent is None:
            chat.send_chat(text)
            return
        resume = self.agent_waiting
        if resume:
            route = "agent"
        elif self.settings.target == "router" and self.router is not None:
            route, text = self.router.choose(text)
        else:
            # the chat target still honours "agente, ..." (no model call): the rest is the chat's
            route, text = prefixed_route(text) or ("chat", text)
        if route == "agent" or self.settings.target == "router":
            self._out(f"{Color.DIM}[ → ] {route}{Color.RESET}")
        self.agent_waiting = False
        if route == "agent":
            # the whole run; its final answer (or its question) is spoken
            self.agent_waiting = self.run_agent(text, resume=resume) == "awaiting_user"
            return
        chat.send_chat(text)  # runs the whole turn, the spoken answer included


def run(prog, args) -> None:
    """``ai voice``: checks what voice input needs, then runs the chat by voice."""
    settings = VoiceSettings.from_config(prog.config, args)
    router = Router(lambda: prog.llm) if settings.target == "router" else None
    try:
        loop = VoiceLoop(settings, router=router, run_agent=prog.run_agent_turn)
        loop.check_service()
    except VoiceInputUnavailable as e:
        func.error(str(e))
        sys.exit(2)
    if not (prog.modules and prog.modules["voice"]) and not getattr(args, "voice_no_tts", False):
        func.out(_t("status.voice_engine_not_loaded", YELLOW=Color.YELLOW, RESET=Color.RESET))
    prog.run_voice(loop)
