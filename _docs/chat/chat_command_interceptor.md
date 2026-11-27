## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| ChatCommandInterceptor | [chat/chat_command_interceptor.py](/chat/chat_command_interceptor.py) |

This component is designed to act as an event listener and command processor within a chat session. Its primary responsibility is to intercept user input that is formatted as a command (e.g., `/save NAME`, `/list`) and route that command to the appropriate handler method. It manages the lifecycle of session commands, including saving, loading, and listing existing chat history files.

Architecturally, `ChatCommandInterceptor` functions as a controller or service layer component attached to the core [Chat](/ai/chat/chat.md) object. It uses the `Chat.EVENT_COMMAND_STARTED` event to trigger its `run` method, which then delegates execution to specific methods based on the command string, interacting with file system operations via `os` and `json` for persistence.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| ChatCommandInterceptor | Class | Manages command interception for a chat session. Initialized with a `Chat` object and a `root_folder`. |
| run | Method | Handles a command by splitting it into parts and determining what action to take based on predefined commands. |
| _session_name | Static Method | Converts a raw string input into a standardized, filesystem-safe session filename, ensuring it ends with `.json`. |
| handle_extra_command | Method | Placeholder for handling custom commands not defined in the standard set. |
| save_session | Method | Saves the current state of the chat session (messages) to a specified JSON file within the root folder. |
| load_session | Method | Loads a chat session from a specified JSON file into the active chat object and prints the history. |
| list_sessions | Method | Scans the root folder and prints a list of all available session files. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The `run` method parses the command text. It checks for specific commands like `/save` or `/load`, which trigger session management logic using `_session_name` to derive filenames. It also checks against the `COMMANDS` tuple for standard commands or against `self.extra_commands` for custom ones.
- **Side Effects:** The code reads from and writes to the filesystem (`os.makedirs`, `open`, `os.listdir`) when executing `save_session`, `load_session`, and `list_sessions`. It also mutates the state of the attached [Chat](/ai/chat/chat.md) object by modifying `self.chat.messages`.
- **Error Handling:** A broad `try...except Exception as e:` block wraps the command execution in `run` to catch any runtime errors during command processing, logging them via `func.error`. The `load_session` method explicitly checks for file existence before attempting to read.

## 4. Dependencies & Configuration
**Environment & Configuration:**
No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `json`, `os`
- **Internal:** [ai.functions](/ai/functions.md), [ai.chat.chat](/ai/chat/chat.md), [ai.color.Color](/ai/color.md), [ai.extras.ConsoleChatReader](/ai/extras/ConsoleChatReader.md)