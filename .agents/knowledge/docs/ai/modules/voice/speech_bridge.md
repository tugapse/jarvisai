# SpeechBridge (`src/ai/modules/voice/speech_bridge.py`)

This file manages the interface between textual content and voice synthesis, handling text cleaning, chunking, and special formatting transformations before passing data to the voice module.

## Look here to
- How to ensure file paths are pronounced naturally when spoken aloud?
- Where to modify the list of default announcements used when entering a code block?
- How to control the debugging output when text chunks are processed?
- What happens to text remaining in the buffer after all input has been fed?
- How to stop speech synthesis mid-stream?

## Not here
- The actual voice processing logic: handled by the injected `voice_module`.
- The definition of `Color` or `format_text`: located in [ai/color.md](/ai/color.md).
- General utility functions like `func.out`: located in [ai/functions.md](/ai/functions.md).

## How it works
### Processing standard text chunks
1. `feed(text)` receives a text chunk.
2. If no ```` is present, `_process_text_chunk(text)` is called (assuming `self.in_code_block` is False).
3. `_process_text_chunk` removes markdown headers (`#+`), bold/italic markers (`**|*`), and list markers (`^\s*(\d+\.|[\-\*])\s+`).
4. File paths are transformed using `_replace_path_for_voice` via regex substitution.
5. The processed text is appended to `self.buffer`.
6. `self.sentence_regex` searches for sentence boundaries in the buffer.
7. If matches exist, the text up to the last match end point is extracted as `chunk`.
8. `chunk` is sent to `_send_to_voice(chunk)`.
9. `self.buffer` is updated to contain the remainder of the text after the split point.

### Processing code blocks
1. `feed(text)` detects ```` delimiters.
2. When a ```` is encountered, `self.in_code_block` is toggled.
3. If entering a code block (`self.in_code_block` becomes True), a random announcement from `self.code_announcements` is sent via `_send_to_voice`.
4. If exiting a code block (`self.in_code_block` becomes False), `_process_text_chunk(part)` is called on the content following the closing ````.

### Finalizing output
1. `flush()` is called to send any remaining text in `self.buffer` if it's not empty and not inside a code block.
2. `_send_to_voice(text)` cleans the text by removing backticks (`\`+`) and calls `self.voice.process_token(cleaned_text)` if the text is non-empty.

## Changing it
### Modifying text cleaning rules
1. Modify the regex substitutions within `_process_text_chunk` to alter how headers, bolding, or list markers are stripped.
2. Ensure the new regex does not conflict with the path replacement regex.

### Changing path transformation behavior
1. Modify the regex in `_process_text_chunk` that calls `_replace_path_for_voice` to target different path patterns.
2. Update `_replace_path_for_voice` to implement the new path formatting logic.

### Altering code block entry announcements
1. Modify the `self.code_announcements` list within `__init__` to change the available phrases.

## Contracts & pitfalls
- The `voice_module` passed to `__init__` must implement a `process_token(text: str)` method and optionally an `abort()` method.
- Text chunks are processed sequentially; the state of `self.buffer` and `self.in_code_block` must be maintained correctly across calls to `feed()`.
- `flush()` must be called when input ceases to ensure buffered text is spoken.
- The sentence regex `r'[.?!]+["\']*(?=\s|\n|$)'` dictates when a chunk is finalized; changes here affect chunking granularity.

## Configuration
No configuration.
