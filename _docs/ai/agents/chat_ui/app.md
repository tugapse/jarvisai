## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| AgentChatApp | [/ai/agents/chat_ui/app.py](/ai/agents/chat_ui/app.py) |

This component implements the primary interactive user interface for the agent system, utilizing `prompt_toolkit` to provide a rich, multi-turn chat experience. Its core responsibility is managing the user input loop, rendering the agent's live output, handling command execution, and orchestrating the interaction between the user and the background agent worker.

It serves as the main controller and presentation layer for the application. It initializes the `ChatIO` interface, builds the agent orchestrator using logic from [ai/agents/agent.md](/ai/agents/agent.md), and manages the application state, including permission prompts and session control, which ties into [ai/agents/chat_ui/bridge.md](/ai/agents/chat_ui/bridge.md) and [ai/agents/chat_ui/renderer.md](/ai/agents/chat_ui/renderer.md).

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| AgentChatCompleter | Class | Provides completion suggestions for commands (starting with `/`) and file mentions (starting with `@`). |
| AgentChatApp | Class | Manages the entire interactive chat session, handling input, state, and communication with the agent. |
| run_agent_chat | Function | Entry point function to initialize and run the interactive agent chat application from the CLI. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The application runs an asynchronous event loop (`run_async`) which manages the UI thread. User input is processed via `KeyBindings`, triggering actions like submitting messages or requesting completions. Turns are executed in a separate daemon `threading.Thread` (`_run_turn`) to prevent UI blocking, communicating results back to the main loop via `loop.call_soon_threadsafe`. File mentions are resolved synchronously using `expand_mentions` by reading local files.
- **Side Effects:** Interacts with the terminal I/O via `print` (via `write`), reads from the filesystem (for history and file attachments), and spawns background threads (`threading.Thread`) to run the agent's processing loop.
- **Error Handling:** Catches exceptions during the orchestrator run loop (`_run_turn`) and reports them to the user. It also handles interruptions (`interrupt`) by detaching the worker thread and discarding its result.

## 4. Dependencies & Configuration
**Environment & Configuration:**
- None

**Module Dependencies:**
- **Standard/External:** `asyncio`, `os`, `re`, `threading`, `time`, `traceback`, `uuid`, `prompt_toolkit`
- **Internal:** [ai/functions.md](/ai/functions.md), [ai/agents/agent_io.md](/ai/agents/agent_io.md), [ai/agents/chat_ui/bridge.md](/ai/agents/chat_ui/bridge.md), [ai/agents/chat_ui/commands.md](/ai/agents/chat_ui/commands.md), [ai/agents/chat_ui/renderer.md](/ai/agents/chat_ui/renderer.md), [ai/agents/session_manager.md](/ai/agents/session_manager.md), [ai/chat/chat.md](/ai/chat/chat.md), [ai/services/directory_manager.md](/ai/services/directory_manager.md)
