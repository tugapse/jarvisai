## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| Chat | [ai/chat/chat.py](/ai/chat/chat.py) |

This component implements the core conversational interface for the application, managing the entire lifecycle of a user-AI dialogue. Its primary responsibility is to accept user input via an interactive prompt session, process commands, manage conversational state (like message history and pending file attachments), and trigger events for external processing.

It serves as the primary controller for the chat experience. It integrates input handling with state management, utilizing events defined in [ai/core/events.md] to communicate user actions to other parts of the system, such as LLM processing or command execution, while providing rich user feedback through custom prompt rendering.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `ChatRoles` | Class | Defines constants for roles used in chat messages (USER, ASSISTANT, SYSTEM, CONTROL, TOOL). |
| `PrefixCompleter` | Class | Provides custom autocompletion suggestions for commands (starting with '/') and file paths (starting with '@'). |
| `Chat` | Class | Manages the chat session, input loop, state, and event triggering. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The `Chat` class operates primarily through a `loop()` method which continuously calls `process_loop_frame()`. This frame handles user input via `prompt_session.prompt()`. Input is parsed to check for file attachments (`@`), commands (`/`), or standard chat messages. If files are pending, they are bundled with the message content before being sent. The system manages state transitions between normal chat, agent mode, and command execution.
- **Side Effects:** The code interacts with the filesystem via `os.scandir` and `open` when handling file attachments (`_handle_file_attachment`). It also interacts with standard I/O streams (`sys.stdout`) for displaying prompts and output.
- **Error Handling:** It catches `KeyboardInterrupt` and `EOFError` during user input to gracefully terminate the chat session. File reading errors during attachment are caught and reported using `func.out`.

## 4. Dependencies & Configuration
**Environment & Configuration:**
- No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `os`, `sys`, `datetime`, `typing`, `prompt_toolkit` (and its submodules: `PromptSession`, `InMemoryHistory`, `DummyOutput`, `ANSI`, `KeyBindings`, `Condition`, `Completer`, `Completion`).
- **Internal:** [ai/functions.md] (as `func`), [ai/core/events.md] (as `Events`), [ai/color.md] (as `Color`, `format_text`), [ai/core/llms/base_llm.md] (as `BaseModel`).
