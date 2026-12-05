# SpeechBridge (`src/ai/modules/voice/speech_bridge.py`)

This file manages the interface between textual content and voice synthesis, handling text cleaning, formatting removal, and intelligent chunking for speech output.

## Look here to
- How to ensure file paths are pronounced naturally when spoken aloud?
- Where to modify the list of default announcements used when entering a code block?
- How to force the remaining buffered text to be spoken when input ends?
- Where to adjust the regex used for splitting text into sentences?

## Not here
- The actual voice synthesis implementation: handled by the `voice_module` passed during initialization.
- The definition of `Color` or `format_text`: found in [ai/color.md](/ai/color.md).
- The general utility functions like `func.out`: found in [ai/functions.md](/ai/functions.md).

## How it works
### Processing text chunks
1. Input text is fed via `feed(text)`.
2. If "```" is present, the text is split; if the state transitions into a code block (`self.in_code_block` becomes True), a random announcement from `self.code_announcements` is sent via `_send_to_voice()`.
3. If the state transitions out of a code block, `_process_text_chunk(part)` is called.
4. If "```" is not present, and the bridge is not in a code block, `_process_text_chunk(text)` is called.
5. `_process_text_chunk` strips markdown/headers, transforms paths using `_replace_path_for_voice`, appends to `self.buffer`, and then uses `self.sentence_regex` to find sentence boundaries.
6. If matches exist, the text up to the last match end is extracted as a `chunk`, buffered text is updated, and `_send_to_voice(chunk)` is called.
7. `flush()` is called to send any remaining buffered text if the input stream has ended and the bridge is not in a code block.
8. `_send_to_voice` cleans the text (removing backticks) and passes it to `self.voice.process_token()`, logging it if `self.debug` is True.

### Handling code blocks
1. `feed(text)` detects "```" delimiters.
2. The state `self.in_code_block` is toggled for each delimiter found.
3. If entering a code block, a random announcement is sent via `_send_to_voice()`.
4. If exiting a code block, the subsequent text is processed via `_process_text_chunk()`.

## Changing it
### Modifying path transformation for voice
1. Locate `_replace_path_for_voice`.
2. Modify the logic inside to change how path segments are replaced (currently replaces `/` with a space).
3. Ensure the regex `r'/(?P<path_content>[\w./-]+)'` in `_process_text_chunk` correctly captures the desired paths.

### Changing sentence splitting behavior
1. Modify the regular expression `self.sentence_regex = re.compile(r'[.?!]+["\']*(?=\s|\n|$)')` in `__init__`.
2. This change affects how `_process_text_chunk` splits the buffer into chunks sent to the voice module.

### Altering code block entry announcements
1. Modify the list `self.code_announcements` within `__init__`.
2. This list is used by `feed()` when `self.in_code_block` transitions to True.

## Contracts & pitfalls
- The `voice_module` passed to `__init__` must implement `process_token(text: str)` and optionally `abort()`.
- The `feed()` method relies on the presence of "```" to correctly toggle `self.in_code_block`.
- Text chunks are only sent to the voice module if they are non-empty after cleaning in `_send_to_voice`.
- `flush()` will only send buffered text if `self.in_code_block` is False.

## Configuration
No configuration.
