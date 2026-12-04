"""
Voice input for ``ai voice``: "hey jarvis" → what you say → the chat → the answer, spoken.

The wake word, the microphone and the end-of-speech detection come from the ``jarvis-wake``
package (light: onnxruntime, sounddevice, numpy). The transcription is done by a ``jarvis-stt``
service reached over HTTP (VOICE_INPUT_URL), so JARVIS itself carries no Whisper/CUDA.
"""
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional

import ai.functions as func
from ai.color import Color
from ai.config import ProgramConfig, ProgramSetting

DEFAULT_URL = "http://127.0.0.1:8178"
DEFAULT_LANGUAGE = "pt"
DEFAULT_PROMPT = "Jarvis, abre o terminal."
DEFAULT_WAKE_MODEL = "hey_jarvis_v0.1"
DEFAULT_THRESHOLD = 0.5
DEFAULT_FOLLOW_UP = 8.0
TARGETS = ("chat",)  # "router" (the model decides where a request goes) comes later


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
                               ("device", "voice_device"), ("audio_file", "voice_audio_file")):
                value = getattr(args, name, None)
                if value is not None:
                    setattr(s, attr, value)
            if getattr(args, "voice_no_beep", False):
                s.beep = False
        if s.target not in TARGETS:
            func.out(f"{Color.YELLOW}[ * ] WAKE_TARGET '{s.target}' isn't available yet; using chat.{Color.RESET}")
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
            "Voice input isn't installed. Run `ai install` and pick \"Voice input\" "
            "(it installs jarvis-wake), and run a jarvis-stt service.") from None
    return WakeListener, SttClient, SttError


_STATUS = {
    "listening": "listening… say \"hey jarvis\"",
    "recording": "recording…",
    "no_speech": "didn't hear anything",
    "empty": "didn't catch that",
}


class VoiceLoop:
    """Listens, sends each utterance to the chat, listens again (with a follow-up window)."""

    def __init__(self, settings: VoiceSettings, out: Callable[[str], None] = None):
        self.settings = settings
        self._out = out or (lambda text: func.out(text))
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
            text = "yes?"
        elif name == "transcribing":
            text = "thinking about what you said…"
        elif name == "warmup_failed":
            text = f"speech-to-text warmup failed: {info.get('error')}"
        else:
            text = _STATUS.get(name)
        if text:
            self._out(f"{Color.DIM}[ 🎙 ] {text}{Color.RESET}")

    def __call__(self, chat) -> None:
        health = self.check_service()
        s = self.settings
        self._out(f"{Color.DIM}[ * ] speech-to-text: {s.url} ({health.get('device', '?')}), "
                  f"language {s.language}, wake word {s.wake_model} ≥ {s.threshold}. Ctrl+C to stop.{Color.RESET}")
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
                    continue
                self._out(f"{Color.CYAN}you ▸{Color.RESET} {utt.text}")
                self.dispatch(chat, utt.text)
                follow_up = s.follow_up

    def dispatch(self, chat, text: str) -> None:
        """Hands the text to its target. Only the chat for now; the router comes later."""
        chat.send_chat(text)  # runs the whole turn, the spoken answer included


def run(prog, args) -> None:
    """``ai voice``: checks what voice input needs, then runs the chat by voice."""
    settings = VoiceSettings.from_config(prog.config, args)
    try:
        loop = VoiceLoop(settings)
        loop.check_service()
    except VoiceInputUnavailable as e:
        func.error(str(e))
        sys.exit(2)
    if not (prog.modules and prog.modules["voice"]) and not getattr(args, "voice_no_tts", False):
        func.out(f"{Color.YELLOW}[ * ] The voice engine isn't loaded, so answers are only printed "
                 f"(`ai install` → Voice Module).{Color.RESET}")
    prog.run_voice(loop)
