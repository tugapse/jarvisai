## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| **pipelines.py** | [modules/server/services/pipelines.py](/modules/server/services/pipelines.py) |

This component manages the lifecycle of defined pipelines, providing mechanisms to locate, read, validate, save, create, and delete pipeline configurations. It enforces strict naming conventions and structural integrity checks on pipeline definitions to ensure they are runnable by the system.

It functions as a core service layer within the application, acting as the interface between the application logic and the persistent storage of pipeline definitions (user and system folders). It relies on [DirectoryManager](/ai/services/directory_manager.md) to abstract file system interactions.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `PipelineError` | Class | Custom exception used to signal pipeline-related errors, carrying an HTTP status code and a detail message. |
| `_folders()` | Function | Returns a list of tuples containing the source name and the absolute path for user and system pipeline directories. |
| `_check_name(name: str)` | Function | Validates that a given name adheres to the allowed character set (letters, digits, '_', '-'). Raises `PipelineError` on failure. |
| `locate(name: str)` | Function | Searches for a pipeline by name, checking the user directory first, then the system directory. Returns `(source, path)` or `None`. |
| `read(name: str)` | Function | Locates a pipeline and reads its content from the file system, returning a dictionary containing the name, source, and content. |
| `validate(content: Any, known_tools: Optional[set])` | Function | Performs structural and semantic validation on pipeline content. Raises `PipelineError` for critical issues and returns a list of warnings for non-critical issues. |
| `_write(path: str, content: dict)` | Function | Writes content to a specified path atomically by writing to a temporary file and then renaming it. |
| `save(name: str, content: Any, known_tools: Optional[set])` | Function | Overwrites an existing pipeline found via `locate(name)` with the provided content after validation. |
| `create(name: str, content: Any, known_tools: Optional[set])` | Function | Creates a new pipeline in the user folder, provided no pipeline with that name already exists. |
| `delete(name: str)` | Function | Removes a pipeline file from the filesystem, preventing deletion of the 'default' pipeline. |
| `list_tools(modules, hil_tools: List[str], totp_tools: set)` | Function | Aggregates and structures available tools from provided modules and user-defined tools, returning a list of tool metadata dictionaries. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The system uses a layered approach: `locate` determines the source, `read` fetches the raw data, `validate` applies schema and business rules, and `save`/`create` handle persistence. Tool listing aggregates tools from both registered modules and user-defined directories.
- **Side Effects:** The code extensively interacts with the filesystem via `os.path.join`, `os.path.isfile`, `os.makedirs`, `os.replace`, and `os.remove`. It also reads and writes JSON data.
- **Error Handling:** `PipelineError` is the primary mechanism for signaling failures, mapping specific issues to HTTP status codes (e.g., 400 for bad input, 404 for not found, 409 for conflict). `read` catches `OSError` and `ValueError` during JSON loading.

## 4. Dependencies & Configuration
**Environment & Configuration:**
No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `json`, `os`, `re`, `typing`
- **Internal:** [ai.services.directory_manager.DirectoryManager](/ai/services/directory_manager.md), [ai.tools.tool_loader.load_and_register_user_tools](/ai/tools/tool_loader.md), [ai.tools.tool_registry.ToolRegistry](/ai/tools/tool_registry.md)