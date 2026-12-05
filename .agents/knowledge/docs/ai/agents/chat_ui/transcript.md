# Transcript (`src/ai/agents/chat_ui/transcript.py`)

This file manages the state, rendering, and scrolling logic for the scrollable transcript display within the chat UI.

## Look here to
- How do I change the maximum number of lines stored in the transcript?
- Where do I modify the scroll step size when using the mouse wheel?
- How can I force the transcript view to always follow the latest output?
- What is the process for wrapping committed text into displayable rows based on window width?
- How is the transcript state updated when new text is appended?

## Not here
- The definition of `UIContent` or `UIControl` is handled by `prompt_toolkit`.
- The logic for text formatting using ANSI codes is handled by `prompt_toolkit.formatted_text`.

## How it works
### Appending new content
1. `append(text)` is called, acquiring the `_lock`.
2. The input `text` is split by newline characters and each line is appended to `self._lines`.
3. A placeholder `None` is appended to `self._wrapped` for each line added.
4. If the total number of lines exceeds `self.max_lines`, the oldest lines are removed from `self._lines` and `self._wrapped`.
5. If lines are dropped, `self._dropped_rows` is updated based on the wrapped rows of the dropped content.

### Generating display rows
1. `rows(width)` is called, acquiring the `_lock`.
2. If the provided `width` differs from `self._width`, `self._width` is set, and `self._wrapped` is reset to `None` for all lines.
3. It iterates through `self._lines`: if `self._wrapped[i]` is `None`, `wrap_fragments` is called on the formatted text of the line, and the result is cached in `self._wrapped[i]`.
4. All cached rows are extended into a single list of `Row`s.
5. If `self.top` is set and `self._dropped_rows` is non-zero, `self.top` is adjusted by subtracting `self._dropped_rows`.
6. `self._dropped_rows` is reset to 0.
7. The complete list of rows is returned.

### Determining visible content
1. `visible(width, height)` is called, setting `self.height` to the provided height.
2. It calls `self.rows(width)` to get all wrapped rows.
3. If `self.top` is `None` or the total rows are less than `height`, `self.top` is set to `None`, and the last `height` rows are returned.
4. Otherwise, the view is constrained: `top` is set to the minimum of the current `self.top` and the maximum possible starting row (`last_top`).
5. `self.top` is updated to `None` if the calculated `top` is at or past `last_top`.
6. The slice `rows[top:top + height]` is returned, along with the count of rows below the view.

### Handling user input
1. `mouse_handler` in `TranscriptControl` intercepts mouse events.
2. `SCROLL_UP` calls `self.scroll(-WHEEL_ROWS)`.
3. `SCROLL_DOWN` calls `self.scroll(WHEEL_ROWS)`.
4. `scroll(delta)` calculates the new top position, respecting the total available rows and the current view height, and updates `self.top`.

## Changing it
### Adjusting the maximum line capacity
1. Modify the `MAX_LINES` constant at the top of the file if a global change is desired.
2. Alternatively, pass a new value to `Transcript(max_lines=N)` when instantiating the `Transcript` object.

### Changing scroll behavior
1. Modify the `WHEEL_ROWS` constant to change the scroll increment when using the mouse wheel.
2. To change how scrolling behaves when reaching the end, modify the logic inside `scroll(delta, total_rows)`.

## Contracts & pitfalls
- The `_lock` must be held whenever accessing or modifying `self._lines`, `self._wrapped`, `self._width`, `self.top`, or `self._dropped_rows` to ensure thread safety during concurrent appends and reads.
- `rows()` relies on `wrap_fragments` correctly handling ANSI codes; if text contains special characters that break `get_cwidth`, wrapping will be incorrect.
- `TranscriptControl.create_content` relies on `self.transcript.visible` to correctly determine the final displayed rows and the "below" count for UI rendering.
- `self.top` being `None` signifies that the view should automatically follow the end of the content.

## Configuration
No configuration.
