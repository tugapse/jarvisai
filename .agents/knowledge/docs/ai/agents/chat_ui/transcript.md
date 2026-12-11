# Transcript (`src/ai/agents/chat_ui/transcript.py`)

This file manages the state, rendering, and scrolling logic for the scrollable transcript display within the chat UI.

## Look here to
- How do I change the maximum number of lines stored in the transcript?
- Where is the logic for wrapping text fragments based on window width?
- How can I implement custom scrolling behavior beyond mouse wheel events?
- What controls the initial view state (following vs. fixed position)?

## Not here
- The definition of `UIContent` or `UIControl` is handled by `prompt_toolkit`.
- The specific formatting of ANSI text is handled by `prompt_toolkit.formatted_text`.

## How it works
### Appending Content
1. `Transcript.append(text)` is called, acquiring the `_lock`.
2. The input `text` is split by newline characters.
3. Each resulting line is appended to `self._lines`, and a placeholder `None` is appended to `self._wrapped`.
4. If the total number of lines exceeds `MAX_LINES`, the oldest lines are removed from `self._lines` and `self._wrapped`.
5. If lines are dropped, `self._dropped_rows` is updated based on the wrapped rows being removed.

### Rendering Rows
1. `Transcript.rows(width)` is called, acquiring the `_lock`.
2. If the provided `width` differs from `self._width`, `self._width` is set, and `self._wrapped` is reset to `None` for all lines.
3. It iterates through `self._lines`. If a line's wrapping (`self._wrapped[i]`) is `None`, `wrap_fragments` is called on the formatted text to generate `Row`s, and the result is cached in `self._wrapped[i]`.
4. If `self.top` is set and rows were dropped (`self._dropped_rows > 0`), `self.top` is adjusted by subtracting `self._dropped_rows`.
5. `self._dropped_rows` is reset to 0.
6. The function returns a flattened list of all `Row`s from all lines.

### Determining Visible View
1. `Transcript.visible(width, height)` is called, setting `self.height` to the provided height.
2. It first calls `self.rows(width)` to get all wrapped rows.
3. If `self.top` is `None` or the total rows are less than `height`, `self.top` is set to `None`, and the last `height` rows are returned.
4. Otherwise, the view is clamped to the last `height` rows (`last_top`).
5. `self.top` is updated to `None` if the calculated `top` is at or past `last_top`, otherwise it is set to the calculated `top`.
6. The function returns the slice of rows to draw and the count of rows below the view.

### Handling Mouse Scroll
1. `TranscriptControl.mouse_handler` checks for `MouseEventType.SCROLL_UP` or `MouseEventType.SCROLL_DOWN`.
2. If detected, `self.transcript.scroll()` is called with `WHEEL_ROWS` or `-WHEEL_ROWS`.
3. `Transcript.scroll(delta)` calculates the new top position, respecting the view height and total row count, and updates `self.top`.

## Changing it
### Adjusting Line Limit
1. Modify the `MAX_LINES` constant at the top of the file.
2. Update the `max_lines` argument in `Transcript.__init__` if you want to allow dynamic configuration.

### Changing Text Wrapping Logic
1. Modify the `wrap_fragments` function to change how `get_cwidth` is used or how line breaks are determined.
2. If changing wrapping affects how `self._dropped_rows` is calculated, update the logic within `Transcript.append`.

### Modifying Scroll Behavior
1. Change the `WHEEL_ROWS` constant to alter the sensitivity of mouse scrolling.
2. Modify `Transcript.scroll` to change how `total` is calculated or how `top` is adjusted when reaching the end.

## Contracts & pitfalls
- `Transcript.append` is thread-safe due to `self._lock`.
- `Transcript.rows` relies on `prompt_toolkit.utils.get_cwidth` for accurate width calculation; changes to this utility will break wrapping.
- The view state (`self.top`) is complex: `None` means "follow the end," while an integer means a fixed scroll position.
- `TranscriptControl.create_content` explicitly adds a status line showing `below` count if `below > 0` and rows exist.
- `Transcript.scroll` uses `self.height` (set by `visible`) to determine the maximum scroll range.

## Configuration
No configuration.
