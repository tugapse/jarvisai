"""
Live text of an agent's answer to the user, read from the raw token stream.

The plain format (see ``agent-out-plain.md``) writes the answer in a ``____@response`` section,
between other sections (thought, notes, the tool call). UIs that stream the answer as it is
written feed every model token to ``ResponseStream.feed`` and show what it returns; ``reset``
starts a new model call. The final ``message`` event of the run stays the authoritative text.
"""

from typing import List

MARKER = "____@"
SECTION = "response"


class ResponseStream:
    """Returns the characters of the ``____@response`` section as they arrive."""

    def __init__(self) -> None:
        self.reset()

    def reset(self) -> None:
        """Forgets the current call: the next token starts a new answer."""
        self._section = ""
        self._line = ""  # the current line, not yet ended
        self._sent = 0  # characters of _line already returned
        self._started = False  # some text of this section was returned (skip its leading blank lines)

    def feed(self, token: str) -> str:
        """Takes one token and returns the answer text it adds (often empty)."""
        out: List[str] = []
        self._line += token
        while "\n" in self._line:
            line, self._line = self._line.split("\n", 1)
            out.append(self._end_line(line))
            self._sent = 0
        if self._section == SECTION and not self._maybe_marker(self._line):
            out.append(self._emit(self._line[self._sent:]))
            self._sent = len(self._line)
        return "".join(out)

    def _end_line(self, line: str) -> str:
        if line.lstrip().startswith(MARKER):
            name = line.lstrip()[len(MARKER):].split(":", 1)[0].strip().lower()
            self._section = name
            self._started = False
            return ""
        if self._section != SECTION:
            return ""
        return self._emit(line[self._sent:] + "\n")

    def _emit(self, text: str) -> str:
        if not self._started:
            text = text.lstrip("\n")
            if not text.strip():
                return ""
            self._started = True
        return text

    @staticmethod
    def _maybe_marker(partial: str) -> bool:
        """The unfinished line may still become a section marker: hold it back."""
        head = partial.lstrip()
        return MARKER.startswith(head) or head.startswith(MARKER)
