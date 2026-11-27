## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| **Chat** | [chat/chat.py](/chat/chat.py) |

This component provides the main interactive command-line interface (CLI) for the AI assistant. Its primary responsibility is managing the conversational flow, handling user input, interpreting commands, and orchestrating the interaction between the user and the underlying AI logic. It maintains the state of the conversation, including message history, pending file attachments, and the current operational mode (e.g., agent mode or multiline mode).

The `Chat` class acts as the central controller for the application's user interaction layer. It utilizes `prompt_toolkit` for rich input handling and integrates with other core services like [ai.functions](/ai/functions.py) and [ai.core.events.Events](/ai/core/events.py) to dispatch events when user actions occur. It manages the lifecycle of the chat session, from initialization to termination.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `ChatRoles` | Class | Defines string constants for roles used in chat messages (USER, ASSISTANT, SYSTEM, CONTROL, TOOL). |
| `PrefixCompleter` | Class | A custom completer that suggests predefined commands (starting with '/') or file paths (starting with '@') based on user input. |
| `Chat` | Class | Manages the entire chat session, handling input, state transitions, and event triggering. |
| `Chat.update_suggestions()` | Method | Dynamically updates the lists of available commands and agents used by the `PrefixCompleter`. |
| `Chat.loop()` | Method | Enters the main execution loop, continuously prompting the user for input until the session is terminated. |
| `Chat.process_loop_frame()` | Method | Executes a single iteration of the chat loop, handling input gathering, command parsing, and state updates. |
| `Chat.send_chat()` | Method | Processes a user message, adds it to the history, and triggers the `EVENT_CHAT_SENT` event to initiate the assistant's response. |
| `Chat.run_command()` | Method | Executes predefined commands (like `/clear` or `/agent`) or delegates to listeners if a command handler is registered. |
| `Chat.terminate_chat()` | Method | Sets the internal termination flag, stopping the main loop gracefully. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The system operates on a state machine driven by the `loop()` and `process_loop_frame()` methods. Input is first checked for file attachment (`@`), then for commands (`/`), or treated as a standard message. If files are pending, they are bundled with the message content before being sent. Agent mode captures the entire input as a task and triggers `EVENT_AGENT_RUN_REQUESTED`.
- **Side Effects:** Reads from the filesystem when handling file attachments (`os.scandir`, `open`). Interacts with the console/terminal via `prompt_toolkit` for input/output. Triggers events via `self.trigger()`, which implies interaction with other components that listen to these events.
- **Error Handling:** Catches `KeyboardInterrupt` and `EOFError` within the prompt session to allow for graceful chat termination. File reading errors during attachment are caught and reported to the user via `func.out`.

## 4. Dependencies & Configuration
**Environment & Configuration:**
No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `os`, `sys`, `datetime`, `typing`, `prompt_toolkit`.
- **Internal:** [ai.functions](/ai/functions.py), [ai.core.events.Events](/ai/core/events.py), [ai.color.Color](/ai/color.py), [ai.core.llms.base_llm.BaseModel](/ai/core/llms/base_llm.py).