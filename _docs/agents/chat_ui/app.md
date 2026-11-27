## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| AgentChatApp | /agents/chat_ui/app.py |

This component provides the primary interactive user interface for the agent chat experience. It manages the entire lifecycle of a multi-turn conversation, handling user input, displaying agent responses, and managing the state of the ongoing interaction. Its core responsibility is to bridge the asynchronous, multi-threaded execution of the agent orchestrator with a responsive, terminal-based user experience.

It acts as the main controller and presentation layer for the chat functionality. It initializes and manages the `ChatIO` interface, which communicates with the [ai.agents.chat_ui.bridge.ChatIO](/ai/agents/chat_ui/bridge.md), and orchestrates the execution flow by spawning worker threads to run the [ai.agents.agent.build_orchestrator](/ai/agents/agent.md) logic. It integrates `prompt_toolkit` for rich terminal interaction.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `AgentChatCompleter` | Class | Handles input completion logic, providing suggestions for commands (`/command`) and file mentions (`@file`). |
| `expand_mentions` | Function | Scans input text for file mentions (`@path`), reads the content of existing files (up to a byte limit), and appends the content to the text. |
| `AgentChatApp` | Class | Manages the entire chat application state, UI construction, and interaction loop. |
| `run_agent_chat` | Function | The entry point function that initializes and runs the `AgentChatApp` for CLI usage. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The `AgentChatApp` constructs a complex `prompt_toolkit` layout featuring a live output area, an input `TextArea`, and a status bar. Conversation turns are managed by spawning a dedicated `threading.Thread` (`_run_turn`) to execute the orchestrator's loop. Input submission triggers either command execution (via `COMMANDS`) or queuing for asynchronous processing. Permission requests are handled asynchronously using `asyncio.Future`.
- **Side Effects:** Reads/writes to the filesystem (for history via `FileHistory` in `_make_history` and for file attachments in `expand_mentions`). Interacts with the terminal via `print` (via `write`) and `app.run_async()`. Spawns background threads (`worker`).
- **Error Handling:** Catches exceptions during orchestrator execution in `_run_turn`, logging them via `func.debug` and displaying an error message to the user. Permission requests use `asyncio.Future` to manage blocking UI states.

## 4. Dependencies & Configuration
**Environment & Configuration:**
No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `asyncio`, `os`, `re`, `threading`, `time`, `traceback`, `uuid`, `typing`.
- **Internal:** [ai.functions](/ai/functions.md), [ai.agents.agent_io.PERMISSION_ALWAYS](/ai/agents/agent_io.md), [ai.agents.agent_io.PERMISSION_NO](/ai/agents/agent_io.md), [ai.agents.agent_io.PERMISSION_YES](/ai/agents/agent_io.md), [ai.agents.chat_ui.bridge.ChatIO](/ai/agents/chat_ui/bridge.md), [ai.agents.chat_ui.renderer](/ai/agents/chat_ui/renderer.md), [ai.agents.chat_ui.commands.COMMANDS](/ai/agents/chat_ui/commands.md), [ai.chat.chat.PrefixCompleter](/ai/chat/chat.md).