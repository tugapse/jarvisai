"""``ai voice``: talk to the chat (or, with the router, the agent). "hey jarvis", say something, hear the answer."""
from ai.cli.base import SUPPRESS, add_command

NAME = "voice"
HELP = "Talk to JARVIS: wake word, speech to text, spoken answers"
DESCRIPTION = """The plain chat, by voice. Say "hey jarvis", then what you want; the answer is
spoken (voice engine) and printed. For a few seconds after an answer you can go on without the
wake word. Ctrl+C to stop.

Needs the "Voice input" engine (`ai install`, it installs jarvis-wake) and a jarvis-stt
service (`jarvis-stt serve`, or `jarvis-stt service install`). Settings: VOICE_INPUT_URL,
VOICE_INPUT_LANGUAGE, WAKE_THRESHOLD, WAKE_FOLLOW_UP_SECONDS, WAKE_BEEP (guide/08).

  ai voice                         talk in Portuguese to the default model
  ai voice -md gemma.json          with another model
  ai voice --language auto         let speech-to-text detect the language
  ai voice --no-tts                answers only printed
  ai voice --target router         the chat or the agent (tools), picked per request
"""

DEFAULTS = {
    "voice_mode": False, "voice_url": None, "voice_language": None, "voice_threshold": None,
    "voice_follow_up": None, "voice_device": None, "voice_no_beep": False, "voice_no_tts": False,
    "voice_audio_file": None, "voice_target": None,
}

LEGACY = {}


def register(subparsers, parent):
    parser = add_command(subparsers, NAME, HELP, DESCRIPTION, parents=[parent],
                         usage="%(prog)s [OPTIONS]")
    # The answers are spoken: load the voice module (TTS) for this run, unless --no-tts.
    parser.set_defaults(voice_mode=True, modules=["voice"])
    parser.add_argument("--url", dest="voice_url", metavar="URL",
                        help="jarvis-stt address (default VOICE_INPUT_URL or http://127.0.0.1:8178)")
    parser.add_argument("--language", dest="voice_language", metavar="LANG",
                        help="pt (default), en, ... or auto")
    parser.add_argument("--threshold", dest="voice_threshold", type=float, metavar="0..1",
                        help="Wake word score that counts (default WAKE_THRESHOLD or 0.5)")
    parser.add_argument("--follow-up", dest="voice_follow_up", type=float, metavar="SECONDS",
                        help="Listen this long after an answer without the wake word (0 = off)")
    parser.add_argument("--device", dest="voice_device", metavar="DEVICE",
                        help="Microphone (sounddevice index or name; default: the system's)")
    parser.add_argument("--no-beep", dest="voice_no_beep", action="store_true",
                        help="No beep on wake and at the end of recording")
    parser.add_argument("--target", dest="voice_target", choices=("chat", "router"),
                        help="chat: everything to the chat (default WAKE_TARGET or chat); router: the "
                             "chat or the agent, picked per request (\"agente, ...\" forces the agent)")
    parser.add_argument("--no-tts", dest="modules", action="store_const", const=[],
                        help="Only print the answers (don't load the voice engine)")
    # Testing: read a wav (16 kHz mono is best) instead of the microphone; exits when it ends.
    parser.add_argument("--audio-file", dest="voice_audio_file", metavar="WAV", help=SUPPRESS)


def add_legacy(parser):
    pass


def voice_command(prog, args, directory_manager) -> None:
    """``ai voice``: runs the chat by voice, then exits."""
    if not getattr(args, "voice_mode", False):
        return
    import sys
    from ai.modules.voice import voice_input
    args.voice_no_tts = not getattr(args, "modules", None)
    voice_input.run(prog, args)
    sys.exit(0)


# Runs once the program is set up; the model itself loads on the first question.
AFTER_MODEL = (voice_command,)
