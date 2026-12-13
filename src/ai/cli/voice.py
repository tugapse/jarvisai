"""ai voice: talk to the chat (or, with the router, the agent). "hey jarvis", say something, hear the answer."""
from ai.cli.base import SUPPRESS, add_command
from ai.services.locale_service import LocaleService


def _t(key: str, /, **kwargs: object) -> str:
    """
    Retrieves a translated string from the LocaleService.

    :param key: The translation key.
    :param kwargs: Additional keyword arguments for formatting.
    :return: The translated string.
    """
    return LocaleService.get_instance().get(f"cli.voice.{key}", **kwargs)


NAME = "voice"
HELP = _t("help.voice_talk_to_jarvis")
DESCRIPTION = (_t("help.voice_description") + "\n")

DEFAULTS = {
    "voice_mode": False, "voice_url": None, "voice_language": None, "voice_threshold": None,
    "voice_follow_up": None, "voice_device": None, "voice_no_beep": False, "voice_no_tts": False,
    "voice_audio_file": None, "voice_target": None,
}

LEGACY = {}


def register(subparsers, parent):
    """
    Registers the 'voice' command with the command parser.

    :param subparsers: The subparsers object to register the command on.
    :param parent: The parent command object.
    """
    parser = add_command(subparsers, NAME, HELP, DESCRIPTION, parents=[parent],
                         usage="%(prog)s [OPTIONS]")
    # The answers are spoken: load the voice module (TTS) for this run, unless --no-tts.
    parser.set_defaults(voice_mode=True, modules=["voice"])
    parser.add_argument("--url", dest="voice_url", metavar="URL",
                        help=_t("help.voice_url"))
    parser.add_argument("--language", dest="voice_language", metavar="LANG",
                        help=_t("help.voice_language"))
    parser.add_argument("--threshold", dest="voice_threshold", type=float, metavar="0..1",
                        help=_t("help.voice_threshold"))
    parser.add_argument("--follow-up", dest="voice_follow_up", type=float, metavar="SECONDS",
                        help=_t("help.voice_follow_up"))
    parser.add_argument("--device", dest="voice_device", metavar="DEVICE",
                        help=_t("help.voice_device"))
    parser.add_argument("--no-beep", dest="voice_no_beep", action="store_true",
                        help=_t("help.voice_no_beep"))
    parser.add_argument("--target", dest="voice_target", choices=("chat", "router"),
                        help=_t("help.voice_target"))
    parser.add_argument("--no-tts", dest="modules", action="store_const", const=[],
                        help=_t("help.voice_no_tts"))
    # Testing: read a wav (16 kHz mono is best) instead of the microphone; exits when it ends.
    parser.add_argument("--audio-file", dest="voice_audio_file", metavar="WAV", help=SUPPRESS)


def add_legacy(parser):
    """
    Adds legacy voice command support to the parser.

    :param parser: The parser object to add legacy commands to.
    """
    pass


def voice_command(prog, args, directory_manager) -> None:
    """
    Runs the voice chat interface, listening for input and speaking responses, then exits.

    :param prog: The program name.
    :param args: The parsed command-line arguments.
    :param directory_manager: The directory management utility.
    :raises SystemExit: Exits the program after the voice session concludes.
    """
    if not getattr(args, "voice_mode", False):
        return
    import sys
    from ai.modules.voice import voice_input
    args.voice_no_tts = not getattr(args, "modules", None)
    voice_input.run(prog, args)
    sys.exit(0)


# Runs once the program is set up; the model itself loads on the first question.
AFTER_MODEL = (voice_command,)