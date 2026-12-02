## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| Pipelines | [src/ai/modules/server/services/pipelines.py](/src/ai/modules/server/services/pipelines.py) |

This component manages the lifecycle of pipeline configurations, providing mechanisms to locate, read, validate, save, create, and delete pipeline definitions. It handles the distinction between user-defined pipelines and system-defined pipelines, ensuring that user overrides take precedence during loading. The core responsibility is to enforce structural and semantic integrity on pipeline JSON objects before they are persisted or executed.

This service acts as the primary interface for pipeline management within the application architecture. It relies heavily on the [DirectoryManager](/ai/services/directory_manager.md) to resolve file paths for both user and system configurations. It integrates validation logic, which references definitions found in [ai/agents/response_format.md](/ai/agents/response_format.md), and provides utility functions for listing available tools via [ai/tools/tool_registry.md](/ai/tools/tool_registry.md) and [ai/tools/tool_loader.md](/ai/tools/tool_loader.md).

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `PipelineError` | Class | Custom exception used to signal specific pipeline errors, carrying an HTTP status code and a detail message. |
| `locate` | Function | Finds the source and full path of an existing pipeline by name, prioritizing user pipelines over system pipelines. Returns `None` if not found. |
| `read` | Function | Reads the content of a pipeline file given its name, returning a dictionary containing the name, source, and loaded content. |
| `validate` | Function | Checks a pipeline content dictionary against structural and semantic rules. Returns a list of warnings if validation passes, or raises `PipelineError` if errors are found. |
| `save` | Function | Overwrites an existing pipeline file with new content, after validating the content. |
| `create` | Function | Creates a new pipeline file in the user directory, provided no pipeline with that name already exists. |
| `delete` | Function | Removes a specified pipeline file from the filesystem, preventing deletion of the 'default' pipeline. |
| `list_tools` | Function | Aggregates and returns a list of all available tools, combining those from loaded modules, the tool registry, and user-defined tools. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The `locate` function iterates through user and system directories to find the first matching pipeline file. `read` uses `json.load` to parse the file content. `validate` performs deep structural checks on the pipeline dictionary, including verifying agent names, checking for valid `response_format` values against known formats, and ensuring prompt file paths are valid and accessible via `DirectoryManager`. `save` and `create` utilize a temporary file swap (`os.replace`) to ensure atomic writing of pipeline files.
- **Side Effects:** Reads from the filesystem (via `open` and `os.path.isfile`), writes to the filesystem (via `open` and `os.replace`), and uses `os.remove` for deletion.
- **Error Handling:** Raises `PipelineError` with specific HTTP status codes (400 for bad input, 404 for not found, 409 for conflict, 500 for I/O errors) during operations like `read`, `save`, and `create`.

## 4. Dependencies & Configuration
**Environment & Configuration:**
- No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `json`, `os`, `re`, `typing`
- **Internal:** [ai/services/directory_manager.py](/ai/services/directory_manager.md), [ai/agents/response_format.py](/ai/agents/response_format.md), [ai/tools/tool_loader.py](/ai/tools/tool_loader.md), [ai/tools/tool_registry.py](/ai/tools/tool_registry.md), [ai/tools/base.py](/ai/tools/base.md)
