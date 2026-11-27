## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| SessionPicker | [agents/chat_ui/session_picker.py](/agents/chat_ui/session_picker.py) |

This component provides a keyboard-driven user interface for selecting a previously run agent session. It allows users to browse, filter, and select a session from a list of available session records, typically used when resuming an agent's work. The interface handles navigation, filtering via text input, and displaying session metadata like age, turns, and summary.

Architecturally, `SessionPicker` functions as a specialized UI controller within the chat interface layer. It consumes a list of session data and uses `prompt_toolkit` to render an interactive selection window. It relies on external rendering utilities, specifically `ai.agents.chat_ui.renderer` (aliased as `R`), to format the displayed session rows.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `format_age` | Function | Calculates a human-readable relative time string from a Unix timestamp. |
| `_one_line` | Function | Truncates a given text string to fit within a specified character limit, appending an ellipsis if truncated. |
| `filter_sessions` | Function | Filters a list of session dictionaries based on a case-insensitive query matching session ID, user request, or last user message. |
| `render_session_row` | Function | Generates the formatted string representation for a single session row, including selection indicators and metadata. |
| `SessionPicker` | Class | Manages the state and interactive display of the session selection UI. Its `run()` method returns the selected session ID or `None`. |
| `pick_session` | Function | A high-level wrapper that initializes and runs the `SessionPicker` with a given list of sessions, returning the selected session ID or `None`. |
| `resolve_session_id` | Function | Attempts to resolve a session ID either by exact match or by finding a unique prefix match among the provided sessions. Raises `ValueError` if the prefix is ambiguous. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The `SessionPicker` maintains an internal index and query string. The `_text` method dynamically renders the visible subset of sessions based on the current index and query. Key bindings handle navigation (up/down, page up/down), filtering (typing), and selection (Enter/Escape). The `format_age` function uses time arithmetic to generate relative time strings.
- **Side Effects:** The component interacts heavily with the terminal environment via `prompt_toolkit` to render the UI and capture user input. The `run()` method blocks execution until the user explicitly selects an option or cancels.
- **Error Handling:** `resolve_session_id` explicitly raises a `ValueError` if a provided query matches more than one session ID, indicating ambiguity. The `_text` method includes a `try...except` block to handle cases where terminal size information cannot be retrieved.

## 4. Dependencies & Configuration
**Environment & Configuration:**
No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `time`, `typing`
- **Internal:** [ai.agents.chat_ui.renderer](/ai/agents/chat_ui/renderer.py)