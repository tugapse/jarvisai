## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| ConsoleChatReader | /ai/extras/console.py |

This component is responsible for reading structured chat history stored in a JSON file and presenting it to the console in a human-readable format. Its primary responsibility involves deserializing the chat history, iterating over individual messages, and applying visual styling to differentiate between user and assistant contributions.

It functions as a presentation layer utility within the broader application architecture. It relies on [ai/chat/chat.md] to determine message roles and utilizes [ai/color.md] to manage terminal color codes, while leveraging [ai/functions.md] for output operations.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `ConsoleChatReader` | Class | Reads and displays chat history from a specified JSON file to the console. |
| `ConsoleTokenFormatter` | Class | Manages the state and processing of individual tokens to apply specific formatting rules. |

## 3. Implementation Details & Side Effects
- **Core Logic:** `ConsoleChatReader` loads JSON data, skips system messages, and calls `_print_chat` for each message. `_print_chat` determines the color based on the message role and uses `color_text` to process the content. `color_text` splits the text into tokens and passes them to `ConsoleTokenFormatter.process_token`. `ConsoleTokenFormatter` tracks a `printing_block` state, toggling colors when it encounters the '``' delimiter.
- **Side Effects:** Writes to standard output (console) via `func.out`. Reads from the filesystem via `Path.read_text()`.
- **Error Handling:** `ConsoleChatReader.load()` explicitly raises `FileNotFoundError` if the input file path does not exist.

## 4. Dependencies & Configuration
**Environment & Configuration:**
No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `json`, `pathlib`
- **Internal:** [ai/chat/chat.md], [ai/color.md], [ai/functions.md]
