## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| Commands | [src/ai/agents/chat_ui/commands.py](/src/ai/agents/chat_ui/commands.py) |

This component defines the available slash commands and associated handlers for the Agent Chat User Interface. Its primary responsibility is to provide users with interactive shortcuts to manage the chat session, view system status, and control the agent's behavior directly from the UI.

This module acts as the command dispatcher layer for the chat UI. It interfaces heavily with the core application state managed by [AgentChatApp](/ai/agents/chat_ui/app.md) and utilizes utilities from [ai/config.md] to manage settings like agent thought visibility. It relies on [ai/agents/session_manager.md] for session persistence and [ai/agents/chat_ui/session_picker.md] for session selection.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `Command` | Class | Data structure holding the name, help text, and handler function for a UI command. |
| `_help` | Function | Displays a list of all available commands and keyboard shortcuts to the application. |
| `_clear` | Function | Resets the current chat session, starting a new one. |
| `_session` | Function | Displays the current session ID, pipeline name, and current working directory. |
| `_resume` | Function | Lists saved sessions in the current directory or switches to a specified session ID. |
| `_pipeline` | Function | Displays the current active pipeline or switches to a named pipeline. |
| `_tools` | Function | Lists all agents currently in the pipeline and the tools they have access to. |
| `_thoughts` | Function | Toggles the display setting for the agent's internal reasoning thoughts. |
| `_exit` | Function | Triggers the application's exit sequence. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The module defines a dictionary `COMMANDS` mapping command strings to `Command` objects. Each command handler function (`_help`, `_clear`, etc.) executes specific logic based on the command's purpose, often involving reading or modifying the state of the `AgentChatApp` instance passed to it.
- **Side Effects:** The handlers interact with the UI by calling `app.write()` to output text to the console/UI buffer. Specific handlers perform file system operations (e.g., `os.getcwd()` in `_session` and `_resume`) and manage application state changes (e.g., `app.new_session()`, `app.switch_session()`, `app.exit()`).
- **Error Handling:** `_resume` includes `try...except ValueError` blocks when resolving session IDs. `_pipeline` uses a general `try...except Exception` block to catch failures when switching pipelines.

## 4. Dependencies & Configuration
**Environment & Configuration:**
- No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `os`, `uuid`, `dataclasses`, `typing`.
- **Internal:** [ai/config.md] (via `ProgramConfig`, `ProgramSetting`), [ai/agents/chat_ui/renderer.md] (via `BOLD`, `GREY`, etc.), [ai/agents/chat_ui/app.md] (via `AgentChatApp` type check), [ai/agents/session_manager.md] (via `AgentSessionManager`), [ai/agents/chat_ui/session_picker.md] (via `render_session_row`, `resolve_session_id`).
