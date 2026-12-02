## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| DirectoryManager | [/ai/services/directory_manager.py](/ai/services/directory_manager.py) |

This component is responsible for abstracting and managing the creation and retrieval of all necessary directories required by the AI application. Its primary function is to ensure that critical paths—such as user data, system logs, configuration files, and agent sessions—exist before any other part of the application attempts to read from or write to them. It handles complex logic for determining the correct root directory based on existing application markers.

The `DirectoryManager` acts as a core infrastructure service within the application architecture. It interfaces with other foundational components like [ai/functions.md] to determine root paths and utilizes [ai/color.md] for logging output during directory creation. It provides specific, high-level accessors for different types of directories (user, system, etc.) rather than exposing raw filesystem operations.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `DirectoryManager` | Class | Manages the creation and retrieval of various necessary directories for the AI application. |
| `get_user_directory()` | Method | Retrieves the path to the main user data directory, intelligently falling back between active and legacy root structures. |
| `get_user_tools_directory()` | Method | Gets the path to the user's tools directory, creating it if it does not exist. |
| `get_user_pipelines_directory()` | Method | Gets the path to the user's pipelines directory, creating it if necessary. |
| `get_user_models_directory()` | Method | Gets the path to the user's models configuration directory, creating it if necessary. |
| `get_user_config_directory()` | Method | Gets the path to the user's configuration directory, creating it if necessary. |
| `get_system_prompts_templates_directory()` | Method | Gets the path to the system-specific prompt templates directory, creating it if necessary. |
| `resolve_prompt_file(prompt_file: str)` | Method | Resolves the path of an agent prompt file, checking user-specific and system-wide locations in order. |
| `get_system_temp_directory()` | Method | Gets the path to the system temporary files directory, creating it if necessary. |
| `get_system_logs_directory()` | Method | Gets the path to the system logs directory, creating it if necessary. |
| `get_agent_sessions_directory()` | Method | Gets the path to the root sessions directory for agents. |
| `get_system_agents_directory()` | Method | Gets the path to the system agents directory, creating it if necessary. |
| `get_system_templates_directory()` | Method | Gets the path to the general system templates directory, creating it if necessary. |
| `get_system_models_directory()` | Method | Gets the path to the system models directory. |
| `get_system_dir()` | Method | Retrieves the path to the main system directory. |
| `get_root_dir()` | Method | Retrieves the path to the application's root directory. |
| `get_system_config_dir()` | Method | Gets the path to the system configuration directory, creating it if necessary. |
| `get_pid_directory()` | Method | Gets the path to the process ID (PID) directory, prioritizing environment variables or falling back to a temporary location. |
| `get_system_pipelines_directory()` | Method | Gets the path to the system pipelines directory, creating it if necessary. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The class initializes by determining root, system, and user paths using helper functions from [ai/functions.md]. Directory creation methods check for existence before calling `os.makedirs`. `get_user_directory` implements a complex path resolution logic, prioritizing the active root if specific markers exist, otherwise checking a legacy user directory structure. `get_pid_directory` dynamically chooses between `$XDG_RUNTIME_DIR` or a temporary directory based on environment availability.
- **Side Effects:** Reads and writes to the filesystem (via `os.path.exists`, `os.makedirs`, `os.path.isfile`). It also reads environment variables (`os.environ.get("XDG_RUNTIME_DIR")`).
- **Error Handling:** Directory creation methods use `os.makedirs(..., exist_ok=True)` or explicit `if not os.path.exists()` checks to prevent race conditions or `FileExistsError`. `resolve_prompt_file` returns `None` if no matching file is found in the checked locations.

## 4. Dependencies & Configuration
**Environment & Configuration:**
- `XDG_RUNTIME_DIR` — Used to determine a preferred, ephemeral location for PID files; if unset or invalid, a fallback temporary directory is used.

**Module Dependencies:**
- **Standard/External:** `os`, `shutil`, `tempfile`
- **Internal:** [ai/color.md], [ai/functions.md]
