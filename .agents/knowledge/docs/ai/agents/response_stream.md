# ResponseStream (`src/ai/agents/response_stream.py`)

This file manages the streaming of an agent's response text by parsing raw tokens to extract content specifically from the `____@response` section.

## Look here to
- How do I start a new agent response stream?
- Where is the logic to identify the start of the `____@response` section?
- How should I feed tokens to get the character-by-character output?
- What controls whether text is emitted when it's not the designated response section?

## Not here
- The definition of the plain format structure: see agent-out-plain.md.
- The overall agent execution flow: see [__init__.md](/__init__.md).

## How it works
### Initializing the Stream
1. An instance of `ResponseStream` is created, which immediately calls `reset()` to clear any prior state.

### Feeding Tokens
1. `feed(token)` is called with a raw token string.
2. The token is appended to `self._line`.
3. A loop checks if `self._line` contains newlines (`\n`). If so, it splits the line, calls `_end_line()` for each resulting line, and resets `self._sent`.
4. If the current section is `SECTION` ("response") and `_maybe_marker(self._line)` is false, `_emit()` is called on the remaining part of `self._line`, and `self._sent` is updated.
5. The accumulated output is returned.

### Processing a Line
1. `_end_line(line)` checks if the stripped line starts with `MARKER` ("____@"). If it does, it parses the section name (e.g., "response") and sets `self._section`, resetting `self._started`.
2. If `self._section` is not `SECTION`, it returns an empty string.
3. Otherwise, it calls `_emit()` on the line content, appending a newline character.

### Emitting Text
1. `_emit(text)` checks `self._started`. If it's the first emission, it strips leading newlines from `text` and sets `self._started = True` if the text is not empty.
2. It returns the text, potentially stripped of leading newlines on the first emission.

## Changing it
### Modifying the response section marker
1. Change the `MARKER` constant if the section delimiter needs to change.
2. Update `_maybe_marker` if the marker needs to be recognized in partial lines differently.
3. Update `SECTION` if the target section name changes.

### Altering how leading blank lines are handled
1. Modify the logic within `_emit()` to change when `self._started` is set to `True` (e.g., if leading blank lines should be included).

## Contracts & pitfalls
- The final authoritative text of the run is the `message` event, not necessarily the stream content.
- `_end_line` relies on the format `____@section_name:details` to correctly set `self._section`.
- `_emit` skips leading blank lines on the very first emission of the response section.
- `_maybe_marker` must correctly handle partial lines that might still resolve to a marker.

## Configuration
No configuration.
