# Pipeline Management (`src/ai/modules/server/services/pipelines.py`)

This file manages the lifecycle (read, validate, save, create, delete) of pipeline configurations stored as JSON files in user and system directories.

## Look here to
- How do I find the path for a pipeline named 'my_pipeline'?
- What are the validation rules for the 'agents' section of a pipeline?
- How do I save a pipeline configuration to override the system default?
- Where is the logic to check if a pipeline exists in the user folder before checking the system folder?
- How can I list all available tools for a pipeline, including those from active modules and user definitions?

## Not here
- The definition of a pipeline structure: handled by the JSON content itself.
- The specific implementation of directory path resolution: handled by [ai/services/directory_manager.md](/ai/services/directory_manager.md).
- The definition of allowed response formats: found in [ai/agents/response_format.md](/ai/agents/response_format.md).
- The logic for loading user-defined tools: handled by [ai/tools/tool_loader.md](/ai/tools/tool_loader.md).

## How it works
### Locating a Pipeline
1. Call `locate(name)`: Checks for `name.json` in the user pipeline directory first, then the system pipeline directory. Returns `(source, path)` or `None`.
2. If found, `read(name)` loads the JSON content from the path, returning a dictionary including `source` and `has_default`.

### Saving/Creating a Pipeline
1. `create(name, content, known_tools)`: Checks if `locate(name)` returns a path (raises 409 if found). If not found, it validates `content` and calls `_write` to save it to the user folder.
2. `save(name, content, known_tools)`: Checks if `locate(name)` returns a path (raises 404 if not found). It validates `content` and calls `_write` to save it to the user folder, overriding any existing file.

### Deleting a Pipeline
1. `delete(name)`: Locates the pipeline. If the source is "system", it raises 409. If the name is "default" and it is not a user override, it raises 409. Otherwise, it removes the file from the user folder.

### Listing Tools
1. `list_tools(modules, hil_tools, totp_tools)`: Gathers tools from three sources:
    a. Iterating through `modules.tool_categories()` or `modules.tool_functions()` to find module-provided tools.
    b. Calling `_module_categories(modules)` to specifically gather tools from knowledge and memory modules.
    c. Loading and registering user tools via `load_and_register_user_tools` from the user tools directory.
2. All found tools are aggregated, sorted by name, and formatted into a list of dictionaries, including permission flags.

## Changing it
### Modifying Pipeline Validation Logic
1. Modify the checks within `validate(content, known_tools)` to enforce new structural requirements on the pipeline JSON.
2. If new required fields are added, ensure the calling code updates its schema expectations.
3. If new validation logic depends on external tool availability, update the `known_tools` set passed to `validate`.

### Changing Pipeline Storage Locations
1. Modify the `_folders()` function to return new directory paths obtained from `DirectoryManager`.
2. Update all functions (`locate`, `read`, `save`, `create`, `delete`) that rely on the output of `_folders()` to use the new paths.

## Contracts & pitfalls
- The user pipeline folder takes precedence over the system pipeline folder during lookup (`locate`).
- Saving a pipeline always writes to the user folder, creating an override of the system default.
- Deleting a pipeline only removes the user copy; if it was a system default, the default reappears on restart.
- The "default" pipeline cannot be deleted unless a user copy exists.
- `_write` ensures atomicity by writing to a temporary file (`.tmp`) before renaming it to prevent corruption.
- `validate` relies on `ai.agents.response_format.FORMATS` being up-to-date for format checking.

## Configuration
No configuration.
