## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| **commands.py** | [agents/chat_ui/commands.py](/agents/chat_ui/commands.py) |

This component defines the command structure and handlers for the agent chat user interface. Its primary responsibility is to map user-inputted slash commands (like `/help` or `/clear`) to specific functions that execute UI actions within the running chat session.

It acts as a controller layer for the chat UI, translating high-level user intent into concrete operations on the `AgentChatApp` instance. It integrates with session management, pipeline switching, and configuration toggling, fitting into the UI interaction layer of the application architecture.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `Command` | Class | Data structure holding the name, help text, handler function, and busy-state allowance for a chat command. |
| `_help` | Function | Displays a comprehensive list of available commands and keyboard shortcuts to the user. |
| `_clear` | Function | Initiates a new, clean chat session, resetting the current state. |
| `_session` | Function | Displays the current session ID, pipeline name, and current working directory. |
| `_resume` | Function | Allows the user to list or switch to a previously saved session within the current directory. |
| `_pipeline` | Function | Displays the current agent pipeline or switches the active pipeline based on user input. |
| `_tools` | Function | Lists all agents currently in the pipeline and details the specific tools available to each agent. |
| `_thoughts` | Function | Toggles the visibility of the agent's internal reasoning or "thoughts" during execution. |
| `_exit` | Function | Triggers the application's exit sequence. |
| `COMMANDS` | Dictionary | A mapping of command strings (e.g., "/help") to their corresponding `Command` objects. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The module initializes a dictionary, `COMMANDS`, by iterating over a list of `Command` objects. Each command handler function (`_help`, `_clear`, etc.) accepts the `AgentChatApp` instance and an argument string. These handlers execute specific logic—such as calling `app.write()` to display output, calling `app.new_session()` to reset state, or calling `app.switch_session()` to change context—based on the command's purpose.
- **Side Effects:** The code interacts heavily with the filesystem via `os.getcwd()` in `_session` and `_resume`. It mutates the state of the `AgentChatApp` instance (e.g., switching sessions, changing pipelines) and writes output to the UI via `app.write()`.
- **Error Handling:** `_resume` catches `ValueError` during session ID resolution, displaying an error message via `app.write(f"{RED}{e}{RESET}")`. `_pipeline` catches a general `Exception` when attempting to switch pipelines, reporting the failure.

## 4. Dependencies & Configuration
**Environment & Configuration:**
No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `os`, `uuid`, `dataclasses`, `typing`.
- **Internal:** [ai.config.ProgramConfig](/ai/config.md), [ai.config.ProgramSetting](/ai/config.md), [ai.agents.chat_ui.renderer.BOLD](/ai/agents/chat_ui/renderer.md), [ai.agents.chat_ui.renderer.GREY](/ai/agents/chat_ui/renderer.md), [ai.agents.chat_ui.renderer.RED](/ai/agents/chat_ui/renderer.md), [ai.agents.chat_ui.renderer.RESET](/ai/agents/chat_ui/renderer.md), [ai.agents.chat_ui.renderer.GREEN](/ai/agents/chat_ui/renderer.md), [ai.agents.chat_ui.app.AgentChatApp](/ai/agents/chat_ui/app.md), [ai.agents.session_manager.AgentSessionManager](/ai/agents/session_manager.md), [ai.agents.chat_ui.session_picker.render_session_row](/ai/agents/chat_ui/session_picker.md), [ai.agents.chat_ui.session_picker.resolve_session_id](/ai/agents/chat_ui/session_picker.md).