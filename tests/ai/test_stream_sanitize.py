"""The chat stream keeps accented and other non-ASCII text (only control characters go)."""
from ai.services.stream_orchestrator import StreamOrchestrator


def _sanitize(text):
    return StreamOrchestrator._sanitize(None, text)


def test_keeps_portuguese_and_emoji():
    for text in ("Olá, já está!", "ação coração", "naïve café", "🙂", "日本語"):
        assert _sanitize(text) == text


def test_drops_control_characters():
    assert _sanitize("a\x00b\x07c\x1bd\x7fe\x85f\r") == "abcdef"
    assert _sanitize("a\tb\nc") == "a\tb\nc"
