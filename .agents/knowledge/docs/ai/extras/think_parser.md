# ThinkingAnimationHandler (`src/ai/extras/think_parser.py`)

This file manages the display state and logic for rendering LLM "thinking" tags (`<think>...</think>`) during streamed output.

## Look here to
- How to change the display modes for thinking indicators (dots, spinner, progressbar).
- Where to hook into the logging mechanism for thinking events (`ThinkingLogManager`).
- How to modify the regex patterns used to detect `<think>` start and end tags.
- How to control whether thinking output is displayed or suppressed (`enable_display`).
- Where to find the logic for clearing the display line during animation updates.

## Not here
- The definition of the `ThinkingLogManager` itself: see [ai/extras/thinking_log_manager.md](/ai/extras/thinking_log_manager.md).
- The core output mechanism used for printing: see [ai/functions.md](/ai/functions.md).
- The overall structure of the AI system: see [ai/__init__.md](/ai/__init__.md).

## How it works
### Processing a token stream
1. The `process_token_and_thinking_state` method accumulates `raw_token_string` into `_token_accumulation_buffer`.
2. Control characters are stripped from the buffer to create `cleaned_buffer`.
3. If `enable_display` is False, the buffer is returned as content, and state remains unchanged.
4. If `THINK_END_PATTERN` matches: If thinking is active, the animation line is cleared via `print_think`, state is reset, and the buffer is updated with content following the end tag. If not active, the end tag is removed from the buffer.
5. If `THINK_START_PATTERN` matches: If not active, thinking state is set to True, logging header is written if `_log_manager` exists, the intro message is printed via `print_think`, and the buffer is updated past the start tag. The content preceding the start tag is returned as displayable text.
6. If thinking is active: `_current_thinking_count` increments, `_log_manager.write_thinking_log` is called if available, `_draw_animation_frame` is executed, and True is returned for active thinking.
7. If neither start nor end tags are found and thinking is not active, and no partial tags are present, the accumulated buffer is returned as displayable content.
8. If partial tags are present, the raw token string is returned as content.

### Drawing an animation frame
1. `_draw_animation_frame` checks `self.mode`.
2. If "dots", it calls `print_think(".", end="", flush=True)`.
3. If "spinner", it calculates an index based on `_current_thinking_count` modulo the spinner length and prints the corresponding character using `print_think`.
4. If "progressbar", it calculates a position based on `_current_thinking_count` and prints the progress bar using `print_think`.

## Changing it
### Changing the display mode
1. Modify the `mode` string passed to `ThinkingAnimationHandler` initialization.
2. Update the logic inside `_draw_animation_frame` to handle the new mode's drawing logic.
3. Ensure `get_max_thinking_indicator_length` is updated if the new mode requires a different maximum line length.

### Changing the tag detection logic
1. Modify the regex patterns `THINK_START_PATTERN`, `THINK_END_PATTERN`, or `PARTIAL_TAG_PATTERN` within the class definition.
2. Verify that the logic in `process_token_and_thinking_state` correctly handles the new tag structures (e.g., ensuring the buffer slicing remains correct).

## Contracts & pitfalls
- The handler relies on `ThinkingLogManager` being correctly initialized if logging is desired.
- The animation drawing relies on `func.out` (from `ai.functions`) being available and functional for real-time output.
- The `_token_accumulation_buffer` must be correctly managed across state transitions (start/end) to prevent data loss.
- The `get_max_thinking_indicator_length` calculation must accurately reflect the longest possible output string for correct line clearing (`\r` + spaces).

## Configuration
No configuration.
