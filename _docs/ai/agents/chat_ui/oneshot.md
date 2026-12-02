## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| OneShotIO | /ai/agents/chat_ui/oneshot.py |

This component provides a specialized implementation of `ChatIO` designed for running a single, non-interactive agent request to completion, mimicking the visual output of the interactive chat interface. Its primary responsibility is to handle the input/output stream for a one-shot run, managing terminal interactions for permission requests and automatically handling replies when running without a TTY.

This class serves as the I/O layer for the agent execution flow, fitting into the service/controller architecture. It interfaces with the core agent logic built via [ai/agents/agent.md] by providing the necessary I/O hooks. It utilizes the rendering capabilities defined in [ai/agents/chat_ui/renderer.md] to ensure consistent output formatting across different execution modes.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `OneShotIO` | Class | ChatIO that prints straight to stdout and asks for permission with blocking `input()`. |
| `blocking_user_input` | Property | Questions are answered inline when someone (or the auto reply) can answer them. |
| `emit` | Method | Handles agent events, specifically incrementing `_tools_since_reply` upon receiving `AgentEventType.TOOL_RESULT`. |
| `request_user_input` | Method | Reads the reply to a USER hand-off. Returns "" if Ctrl+C or EOF is encountered. |
| `write` | Method | Writes text to the configured output stream, stripping ANSI escape codes if the output stream is not a TTY. |
| `request_permission` | Method | Renders a permission prompt and blocks waiting for user input, returning the corresponding `PERMISSION_` constant. |
| `_rows` | Static Method | Calculates the number of terminal rows required to display a given string, accounting for line wrapping based on terminal width. |
| `_erase_rows` | Method | Moves the cursor up and clears lines in the terminal to erase previously rendered prompts/boxes, only if color and terminal size permit. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The `OneShotIO` class manages the state of a one-shot run, tracking tool usage since the last user reply (`_tools_since_reply`). It conditionally routes input handling: blocking `input()` when interactive, or using a pre-configured `auto_reply` when non-interactive. The `request_user_input` method specifically handles signal interception for graceful termination during interactive waits.
- **Side Effects:** Interacts with `sys.stdout` and `sys.stdin` for all output and input operations. It manipulates the terminal state by moving the cursor and clearing lines (`_erase_rows`).
- **Error Handling:** `request_user_input` catches `EOFError`, `KeyboardInterrupt`, and `OSError` during user input to ensure the run terminates gracefully by returning an empty string.

## 4. Dependencies & Configuration
**Environment & Configuration:**
- No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `re`, `shutil`, `signal`, `sys`, `threading`, `time`, `typing`.
- **Internal:** [ai/agents/agent_io.md] (via `AgentEventType`, `PERMISSION_ALWAYS`, etc.), [ai/agents/chat_ui/renderer.md] (via `R`), [ai/agents/chat_ui/bridge.md] (via `ChatIO`).
