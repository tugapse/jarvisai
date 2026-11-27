## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| **PromptManager** | [modules/server/services/prompt_manager.py](/modules/server/services/prompt_manager.py) |

This component is responsible for managing the complete lifecycle of prompt files within a designated, secure root directory. It provides robust functionality to list, load, save, and delete prompts, ensuring that all operations are confined strictly within the defined storage boundaries. The core responsibility is to abstract file system interactions into a safe, predictable interface for prompt retrieval and persistence.

This class functions as a critical service layer component within the application architecture. It acts as the authoritative interface for prompt data, mediating between the application logic and the physical storage of prompt templates. It relies on path validation to prevent security vulnerabilities like directory traversal, ensuring that interactions remain within the scope defined by its `root_dir`.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `PromptError` | Class | Base exception for prompt-related errors. |
| `PromptNotFoundError` | Class | Raised when a requested prompt file does not exist. |
| `InvalidPathError` | Class | Raised when a provided path would escape the root prompt directory. |
| `PromptAccessError` | Class | Raised on generic access/IO errors while handling prompts. |
| `PromptManager` | Class | Manages the lifecycle of prompt files, allowing for listing, loading, saving, and deleting prompts within a specified root directory. |
| `list_prompts` | Method | List all prompts (as files) under the root directory. Optionally filter by a sub-folder. |
| `load_prompt` | Method | Load a single prompt by its path. |
| `save_prompt` | Method | Save (or overwrite) a prompt file with the provided content. |
| `read_prompt` | Method | Backward-compatible alias for load_prompt. |
| `create_prompt` | Method | Backward-compatible alias for saving a new prompt file. |
| `update_prompt` | Method | Backward-compatible alias for updating an existing prompt file. |
| `delete_prompt` | Method | Delete a specific prompt file. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The `PromptManager` uses `pathlib.Path` objects extensively to handle file system operations. Path resolution is strictly controlled via `_resolve_prompt_path`, which verifies that the resolved path remains a descendant of `self.root_dir` and checks for `..` components before accessing the file system. Listing prompts uses `rglob("*.md")` to recursively find all Markdown files.
- **Side Effects:** Reads from and writes to the filesystem (via `open`, `mkdir`, `unlink`). It also calls the provided `self.logger` if configured.
- **Error Handling:** Explicitly raises `PromptNotFoundError` when a file is expected but missing, `InvalidPathError` when path traversal is attempted, and `PromptAccessError` for general I/O failures during read/write/delete operations.

## 4. Dependencies & Configuration
**Environment & Configuration:**
No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `pathlib`, `typing`, `os`
- **Internal:** None