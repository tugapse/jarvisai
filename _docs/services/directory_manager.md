## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| DirectoryManager | /services/directory_manager.py |

This component is responsible for abstracting and managing the creation and retrieval of all necessary directories required for the AI application to operate correctly. It ensures that critical paths—such as user data, system logs, system templates, and configuration files—exist before any other part of the application attempts to read or write to them.

It serves as a core utility service within the application architecture. It interfaces with low-level system operations (like path resolution and directory creation) to provide consistent, application-specific directory paths, allowing other services to operate without needing to know the underlying filesystem structure.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `DirectoryManager` | Class | Manages the creation and retrieval of various necessary directories for the AI application. |
| `get_user_directory()` | Method | Retrieves the path to the main user data directory, intelligently preferring the active root directory over a legacy one based on asset presence. |
| `get_user_tools_directory()` | Method | Gets the path to the user's tools directory, creating it if it does not exist. |
| `get_user_pipelines_directory()` | Method | Gets the path to the user's pipelines directory, creating it if necessary. |
| `get_user_models_directory()` | Method | Gets the path to the user's models configuration directory, creating it if necessary. |
| `get_user_config_directory()` | Method | Gets the path to the user's configuration directory, creating it if necessary. |
| `get_system_prompts_templates_directory()` | Method | Gets the path to the system-specific prompt templates directory, creating it if necessary. |
| `resolve_prompt_file(prompt_file: str)` | Method | Searches for a prompt file first in the user's system-prompt directory, then in the system-prompt directory, returning the absolute path or None. |
| `get_system_temp_directory()` | Method | Gets the path to the system temporary files directory, creating it if necessary. |
| `get_system_logs_directory()` | Method | Gets the path to the system logs directory, creating it if necessary. |
| `get_agent_sessions_directory()` | Method | Returns the fixed path for agent sessions: `<root>/sessions/agents`. |
| `get_system_agents_directory()` | Method | Gets the path to the system agents directory, creating it if necessary. |
| `get_system_templates_directory()` | Method | Gets the path to the general system templates directory, creating it if necessary. |
| `get_system_models_directory()` | Method | Returns the path to the system models directory. |
| `get_system_dir()` | Method | Retrieves the path to the main system directory. |
| `get_root_dir()` | Method | Retrieves the path to the application's root directory. |
| `get_system_config_dir()` | Method | Gets the path to the system configuration directory, creating it if necessary. |
| `get_pid_directory()` | Method | Gets the path to the process ID (PID) directory, prioritizing `XDG_RUNTIME_DIR` or falling back to a temp directory based on user ID. |
| `get_system_pipelines_directory()` | Method | Gets the path to the system pipelines directory, creating it if necessary. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The class initializes by resolving root, system, and user paths using helper functions like `func.get_root_directory()`. Directory retrieval methods primarily check for existence using `os.path.exists()` and create directories using `os.makedirs()` if they are missing. The `get_user_directory` method implements a complex fallback logic: it checks for markers (`task`, `tools`, `pipelines`) in the primary root directory; if absent, it checks the user directory; if that fails, it checks the legacy user directory before finally returning the standard user directory.
- **Side Effects:** The code extensively interacts with the filesystem, performing reads (`os.path.exists`, `os.path.isfile`) and writes (`os.makedirs`) to create directories. It also calls `func.debug` which implies logging/output side effects.
- **Error Handling:** Directory creation uses `os.makedirs(..., exist_ok=True)` in some methods to prevent race conditions or errors if the directory is created by another process concurrently. The `get_pid_directory` method handles the absence of `XDG_RUNTIME_DIR` by falling back to `tempfile.gettempdir()`.

## 4. Dependencies & Configuration
**Environment & Configuration:**
- `XDG_RUNTIME_DIR` — Used by `get_pid_directory` to locate a preferred, ephemeral runtime directory for PID files.

**Module Dependencies:**
- **Standard/External:** `os`, `shutil`, `tempfile`
- **Internal:** [ai.color](/ai/color.md), [ai.functions](/ai/functions.md)