## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| PromptManager | /ai/modules/server/services/prompt_manager.py |

This component is responsible for managing the entire lifecycle of prompt files within a defined, secure root directory. Its primary responsibility is to provide robust methods for listing, loading, saving, and deleting prompt assets, while strictly enforcing path validation to prevent unauthorized directory traversal.

The `PromptManager` acts as a core service layer component within the application architecture. It abstracts file system interactions related to prompts, ensuring that all operations are confined to the designated storage area, thereby providing a controlled interface for other services, such as those potentially interacting with [ai/modules/server/services/prompt_manager.md] for prompt retrieval.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `PromptManager` | Class | Manages the lifecycle of prompt files, allowing for listing, loading, saving, and deleting prompts within a specified root directory. |
| `list_prompts` | Method | List all prompts (as files) under the root directory. Optionally filter by a sub-folder. |
| `load_prompt` | Method | Load a single prompt by its path. |
| `save_prompt` | Method | Save (or overwrite) a prompt file with the provided content. |
| `read_prompt` | Method | Backward-compatible alias for load_prompt. |
| `create_prompt` | Method | Backward-compatible alias for saving a new prompt file. |
| `update_prompt` | Method | Backward-compatible alias for updating an existing prompt file. |
| `delete_prompt` | Method | Delete a specific prompt file. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The class uses `pathlib.Path` objects to manage file system interactions. The critical logic resides in `_resolve_prompt_path`, which verifies that any requested path, even after resolving, remains within the initialized `root_dir` to prevent directory traversal attacks. Listing uses `rglob("*.md")` for recursive searching.
- **Side Effects:** Reads from and writes to the filesystem (reading/writing `.md` files, creating directories via `mkdir`).
- **Error Handling:** Explicitly raises custom exceptions: `PromptNotFoundError` if a file is missing, `InvalidPathError` if path traversal is attempted, and `PromptAccessError` for general I/O failures.

## 4. Dependencies & Configuration
**Environment & Configuration:**
- None

**Module Dependencies:**
- **Standard/External:** `pathlib`, `typing`, `os`
- **Internal:** [ai/modules/server/services/prompt_manager.md]
