## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| **tools_search** | [modules/tools_search/tools.py](/modules/tools_search/tools.py) |

This component provides two primary tools, `smart_search` and `grep_file`, designed to facilitate code discovery across a project or within a single file. `smart_search` offers broad, recursive searching across file names and contents using regex or plain text, while `grep_file` allows for precise, context-aware searching within a specified file.

These tools function as core utility services within the application's search and introspection layer. They abstract complex filesystem traversal and pattern matching, allowing other parts of the system to locate definitions, usages, or specific content blocks without needing low-level I/O operations.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `smart_search(**kwargs)` | Function | Searches the project (or a specified folder) for a pattern in file names or contents. Returns matched filenames, content lines, and pagination metadata. |
| `grep_file(**kwargs)` | Function | Finds lines matching a pattern within a single specified file, including surrounding context and line numbers. |

## 3. Implementation Details & Side Effects
- **Core Logic:** `smart_search` uses `os.walk` for directory traversal, applying exclusion logic based on configured directories. It attempts to use the external `grep` utility if available; otherwise, it falls back to a custom Python implementation (`_python_grep`). `grep_file` reads the entire target file into memory and uses Python's `re` module to find matches, then formats the output with context lines.
- **Side Effects:** Reads and writes to the filesystem (via `os.walk`, `open`). Spawns external processes (`subprocess.run` calling `grep`).
- **Error Handling:** Both functions wrap their core logic in `try...except` blocks, returning a dictionary with `"status": "FAILED"` and an `"error"` message upon any exception. `smart_search` handles invalid pattern inputs and pagination errors gracefully.

## 4. Dependencies & Configuration
**Environment & Configuration:**
No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `os`, `re`, `shutil`, `subprocess`, `typing`
- **Internal:** [ai.tools.base](/ai/tools/base.md)