# Pipeline Management (`ai/modules/server/services/pipelines.py`)

This file provides the core logic for locating, reading, validating, saving, creating, and deleting pipeline definitions used by the web editor.

## Look here to
- find the path to an existing pipeline, prioritizing user definitions over system ones
- check if a pipeline definition is structurally valid before saving or running
- implement the logic for saving changes back to a pipeline file
- determine the list of available tools for a pipeline based on loaded modules and user tools
- handle the creation of a new pipeline specifically in the user directory
- understand the constraints on pipeline names and content structure

## Not here
- The specific structure of pipeline content (e.g., agent definitions) is detailed in the pipeline JSON itself.
- The exact implementation of directory path resolution is handled by [ai/services/directory_manager.py](/ai/services/directory_manager.md).
- The definition of allowed response formats is in [ai/agents/response_format.py](/ai/agents/response_format.md).
- The logic for loading user tools is in [ai/tools/tool_loader.py](/ai/tools/tool_loader.md).

## How it works
### Locating an existing pipeline
1. `locate(name)` is called, which first checks the user pipeline directory via `_folders()` and then the system pipeline directory.
2. If a file exists, it returns `(source, path)`. Otherwise, it returns `None`.

### Reading a pipeline
1. `read(name)` calls `locate(name)` to get the path.
2. If found, it opens the file, loads the JSON content using `json.load(f)`, and returns a dictionary containing the name, source, and content.
3. Errors are raised if the pipeline is not found (404) or if file reading/parsing fails (500).

### Validating pipeline content
1. `validate(content, known_tools)` checks if `content` is a dictionary and contains a non-empty `agents` object.
2. It verifies that `entry_point` exists within `agents`.
3. It checks `max_iterations` is a positive integer.
4. It iterates over agents, validating agent names, ensuring `prompt_file` is a valid, non-absolute path within the system prompt directory, and checking `response_format` against formats imported from `ai.agents.response_format.FORMATS`.
5. It checks that `tools` is a list of strings and warns if any tool is not in `known_tools`.
6. It validates `allowed_targets` against known agent names and special targets (`USER`, `STOP`).
7. If any errors are found, it raises `PipelineError(400, errors)`.

### Saving an existing pipeline
1. `save(name, content, known_tools)` calls `locate(name)` to find the original path.
2. It calls `validate(content, known_tools)` to check the new content.
3. It calls `_write(path, content)`, which writes the content to a temporary file and then atomically renames it to the target path.

### Creating a new pipeline
1. `create(name, content, known_tools)` checks if `locate(name)` returns anything; if so, it raises `PipelineError(409, ...)` because it already exists.
2. It validates the content.
3. It determines the user folder path via `_folders()` and calls `_write()` to create the new file.

### Deleting a pipeline
1. `delete(name)` checks if the name is "default" (which is forbidden).
2. It calls `locate(name)` to find the file path.
3. If found, it uses `os.remove(path)` to delete the file.

### Listing available tools
1. `list_tools(...)` aggregates tools from provided `modules` (checking for `tool_categories` or `tool_functions`).
2. It loads and registers user tools from the user tools directory using `load_and_register_user_tools` and `ToolRegistry`.
3. It iterates over all found tools, retrieves their description, and determines if they require permission based on `hil_tools`, `totp_tools`, or internal tool approval checks (`tool_requires_approval`).
4. The final list is returned sorted by tool name.

## Changing it
### Modifying pipeline validation rules
1. Update the checks within `validate(content, known_tools)` for specific keys (e.g., changing the required type for `max_iterations`).
2. If the validation logic relies on external format definitions, ensure the corresponding change is made in [ai/agents/response_format.py](/ai/agents/response_format.md).

### Changing pipeline storage locations
1. Modify the `_folders()` function to return different directory paths retrieved from `DirectoryManager`.
2. Ensure that any related callers expecting the structure of the returned tuple `(source, folder)` are updated.

### Altering tool discovery mechanism
1. Modify `list_tools` to incorporate new ways modules expose tools (e.g., adding support for a new attribute on the `modules` object).
2. If user tool loading changes, update the call to `load_and_register_user_tools` in [ai/tools/tool_loader.py](/ai/tools/tool_loader.md).

## Contracts & pitfalls
- The user pipeline directory takes precedence over the system pipeline directory when locating a pipeline.
- Pipeline names must strictly match the regex `[A-Za-z0-9_-]+` (checked by `_check_name`).
- `_write` guarantees atomic file replacement using a temporary file (`.tmp`) to prevent corruption during save operations.
- `validate` assumes that if `prompt_file` is provided, it must resolve correctly relative to the system prompt directory structure managed by `DirectoryManager`.
- The `delete` function explicitly prohibits deletion of the pipeline named "default".

## Configuration
No configuration.
