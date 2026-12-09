# ThinkingAnimationHandler (`src/ai/extras/think_parser.py`)

This file manages the display, state tracking, and animation of LLM "thinking" tags (`<think>...</think>`) received during streaming output.

## Look here to
- How to change the display modes for thinking indicators (dots, spinner, progressbar).
- Where to modify the regex patterns for detecting `<think>` start/end tags.
- How to control when the thinking animation is drawn or logged.
- How to adjust the maximum length calculation for clearing the thinking line.

## Not here
- The core logic for writing session headers or individual thinking logs is in [ai/extras/thinking_log_manager.md](/ai/extras/thinking_log_manager.md).
- The underlying output mechanism used for printing is defined in [ai/functions.md](/ai/functions.md).
- The overall structure of the AI system is defined in [ai/__init__.md](/ai/__init__.md).

## How it works
### Processing a token stream
1. The `process_token_and_thinking_state` method accumulates `raw_token_string` into `_token_accumulation_buffer` and cleans control characters.
2. It checks for the `THINK_END_PATTERN`. If found and thinking is active, it clears the animation line, resets state variables, and returns the remaining content.
3. It checks for the `THINK_START_PATTERN`. If found and thinking is inactive, it sets `_is_thinking_active` to True, logs the session header if necessary, prints the initial prefix, and returns the content *before* the start tag.
4. If thinking is active, it increments `_current_thinking_count`, logs the token via `_log_manager`, calls `_draw_animation_frame()`, and returns empty content.
5. If not in a tag state, it checks for `PARTIAL_TAG_PATTERN`. If no partial tag is found, it returns the accumulated buffer as normal output; otherwise, it returns the raw token string.

### Drawing an animation frame
1. `_draw_animation_frame` is called when `_is_thinking_active` is True.
2. It checks `self.mode`:
    - If "dots", it prints a single dot (`.`).
    - If "spinner", it calculates an index based on `_current_thinking_count` modulo the spinner character list length and prints the corresponding character.
    - If "progressbar", it calculates a position based on `_current_thinking_count` and prints a progress bar using '#' characters.

## Changing it
### Changing the animation display mode
1. Modify the `mode` parameter during `ThinkingAnimationHandler` initialization.
2. Update the logic inside `_draw_animation_frame` to support new modes or adjust existing ones.
3. Ensure `self.mode` is correctly lowercased in `__init__`.

### Modifying tag detection
1. Change the regular expressions defined by `THINK_START_PATTERN`, `THINK_END_PATTERN`, or `PARTIAL_TAG_PATTERN` at the class level.
2. Test the changes by feeding streams containing various tag variations into `process_token_and_thinking_state`.

## Contracts & pitfalls
- The handler relies on `_token_accumulation_buffer` being correctly managed across calls to maintain state integrity.
- If `enable_display` is False, the buffer is cleared immediately upon processing, meaning state tracking for thinking is bypassed.
- The animation drawing relies on ANSI escape codes (`\033[2K`) and assumes the output stream supports them when `show_animation` is True.
- The `get_max_thinking_indicator_length` calculation assumes the progress bar length is fixed by `PROGRESS_BAR_LENGTH`.

## Configuration
No configuration.
