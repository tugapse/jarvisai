## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| ConsoleChatReader | /extras/console.py |

This component is responsible for reading structured chat history stored in a JSON file and presenting it to the console in a human-readable format. Its primary responsibility is to parse the chat history, determine the speaker's role (User or Assistant), and apply visual styling to distinguish between messages.

It functions as a presentation layer utility, fitting into the application's I/O handling architecture. It consumes data structures defined by the chat history format and utilizes components like [ai.color.Color](/ai/color.md) and [ai.chat.chat.ChatRoles](/ai/chat/chat.md) to manage display logic.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| ConsoleChatReader | Class | Reads and displays chat history from a specified JSON file. |
| ConsoleTokenFormatter | Class | Manages the state and processing of individual tokens for formatting. |

## 3. Implementation Details & Side Effects
- **Core Logic:** `ConsoleChatReader` loads JSON data, iterates over messages, and calls `_print_chat` for each. `_print_chat` checks the role and uses `color_text` to format the content. `ConsoleTokenFormatter` processes tokens, toggling a `printing_block` state when it encounters '``' to apply specific coloring rules.
- **Side Effects:** Reads from the filesystem (via `Path.read_text()`) and writes to standard output (via `func.out`).
- **Error Handling:** Raises `FileNotFoundError` if the specified JSON file path does not exist.

## 4. Dependencies & Configuration
**Environment & Configuration:**
No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `json`, `pathlib`
- **Internal:** [ai.chat.chat.ChatRoles](/ai/chat/chat.md), [ai.color.Color](/ai/color.md), [ai.functions](/ai/functions.md)