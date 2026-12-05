# SessionPicker (`ai/agents/chat_ui/session_picker.py`)

This file provides an interactive, keyboard-driven interface for selecting a specific agent session from a list, primarily used when resuming an agent session via `ai agent --resume`.

## Look here to
- How to change the filtering logic when a user types in the prompt?
- Where is the logic for displaying session age (e.g., '5m ago') calculated?
- How to modify the keyboard shortcuts for navigation (e.g., changing 'up' or 'enter')?
- Where is the session list truncated or paginated when there are many sessions?
- How to alter the visual representation of a single session row?

## Not here
- The definition of the rendering styles (e.g., `R.BOLD`, `R.GREY`): found in [ai/agents/chat_ui/renderer.md](/ai/agents/chat_ui/renderer.md).
- The core agent execution logic: handled elsewhere.
- The overall application entry point: likely in [ai/__init__.py](/ai/__init__.md).

## How it works
### SessionPicker Initialization and Display
1. `SessionPicker` is initialized with a list of `sessions`.
2. The `_build()` method constructs a `prompt_toolkit.application.Application` using a `Layout` containing a `FormattedTextControl` that calls `self._text()`.
3. `self._text()` calculates the visible sessions using `filter_sessions(self.sessions, self.query)`.
4. It determines the visible range (`start` to `end`) based on `VISIBLE_ROWS` and the current `self.index`.
5. It iterates through the visible rows, calling `render_session_row` for each, which formats the session data (age, turns, summary) into a string.
6. The final string is wrapped in `ANSI` and returned to the `FormattedTextControl`.
### User Interaction Flow
1. The `Application` runs via `self.app.run()`.
2. User input triggers key bindings defined in `_build()`:
    - Arrow keys/PageUp/PageDown modify `self.index`.
    - Typing updates `self.query` and resets `self.index` to 0.
    - Pressing 'enter' calls `_enter`, which exits the application, returning the `session_id` of the currently selected row.
    - Pressing 'escape' or 'c-c' calls `_cancel`, exiting the application with `None`.
3. The `pick_session` function acts as the entry point, instantiating `SessionPicker` and calling `run()`.

## Changing it
### Adjusting Session Filtering Criteria
1. Modify the `filter_sessions` function.
2. Update the logic to check against new fields in the session dictionary.
3. Ensure the query stripping and lowercasing logic remains consistent.
### Changing Visible Row Count
1. Modify the constant `VISIBLE_ROWS` at the top of the file.
2. Adjust the calculation of `start` and `end` within `_text()` if the change impacts pagination logic significantly.
### Modifying Session Row Display Logic
1. Modify the `render_session_row` function.
2. Adjust how `age`, `turns`, or `summary` are constructed using the session dictionary keys.
3. If visual styling needs changing, reference the styles defined in [ai/agents/chat_ui/renderer.md](/ai/agents/chat_ui/renderer.md).

## Contracts & pitfalls
- `SessionPicker.run()` returns `None` if the user cancels (via 'esc' or 'c-c') or if the initial session list is empty.
- `render_session_row` assumes `session` dictionary contains keys like `updated_at`, `turns`, `user_request`, and `last_user_message`. Missing keys default to safe values (e.g., 0 turns, "(no request)").
- `resolve_session_id` raises `ValueError` if the provided `query` matches more than one session ID prefix.
- The application relies on `prompt_toolkit` being available and correctly configured for terminal interaction.

## Configuration
No configuration.
