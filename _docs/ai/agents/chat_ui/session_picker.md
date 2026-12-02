## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| SessionPicker | /ai/agents/chat_ui/session_picker.py |

This component provides an interactive, keyboard-driven interface for users to select a specific agent session from a list. It is designed to be used when an agent needs to resume a previous conversation, offering filtering, navigation, and selection capabilities within a terminal environment.

It functions as a presentation and interaction layer, sitting atop the raw session data. It utilizes the rendering utilities found in [ai/agents/chat_ui/renderer.md] to display session metadata, and it is called by higher-level logic that requires a specific session ID, such as the command-line interface entry point.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `format_age` | Function | Calculates and returns a human-readable string representing the time difference between a given timestamp and the current time. |
| `_one_line` | Function | Truncates a given text string to a specified limit, appending an ellipsis if truncation occurs. |
| `filter_sessions` | Function | Filters a list of session dictionaries based on a case-insensitive query matching session ID, user request, or last user message. |
| `render_session_row` | Function | Generates the formatted string representation for a single session row, including selection indicators and metadata. |
| `SessionPicker` | Class | Manages the interactive session selection process. Its `run()` method executes the interactive prompt and returns the chosen session ID or `None`. |
| `pick_session` | Function | A convenience wrapper that initializes and runs the `SessionPicker` with a provided list of sessions, returning the selected session ID or `None`. |
| `resolve_session_id` | Function | Attempts to resolve a session ID either by exact match or by finding a unique prefix match within the provided session list. Raises `ValueError` if the prefix is ambiguous. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The `SessionPicker` class builds a `prompt_toolkit.Application` to handle user input. It maintains an index to track the currently highlighted session. The `_text` method dynamically renders the list, applying filtering based on the `query` property. Navigation is handled by key bindings (`up`, `down`, `pageup`, `pagedown`), and selection is finalized upon pressing Enter.
- **Side Effects:** The component interacts heavily with the terminal environment via `prompt_toolkit`, which involves reading user input and writing formatted text to standard output. The `run()` method blocks execution until the user explicitly cancels or selects an item.
- **Error Handling:** `_text` includes a `try...except` block to handle potential errors when retrieving terminal size, defaulting to a width of 100. `resolve_session_id` explicitly raises a `ValueError` if the provided query matches more than one session ID.

## 4. Dependencies & Configuration
**Environment & Configuration:**
No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `time`, `typing`
- **Internal:** [ai/agents/chat_ui/renderer.md]
