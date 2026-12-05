# PromptLoader (`src/ai/services/prompt_loader.py`)

This file manages the logic for locating, reading, and injecting system prompts into the AI interaction pipeline by checking explicit paths, configuration directories, and built-in defaults.

## Look here to
- How to change the order in which system prompt locations are searched (explicit path, user templates, system templates, built-in default).
- Where to modify the default system prompt string if all file loading fails.
- How to force the system prompt to load from a specific, hardcoded path instead of configuration.
- What happens when the configured system prompt file is found but is empty.

## Not here
- The structure or definition of the `ProgramConfig` object ([ai/config.md](/ai/config.md)).
- The mechanism for template replacement itself ([ai/core/template_injection.md](/ai/core/template_injection.md)).
- The root directory resolution logic ([ai/functions.md](/ai/functions.md)).

## How it works
### Loading system prompt via explicit path
1. Check if `system_file_setting` is provided and if `os.path.exists(system_file_setting)` is true.
2. If true, `resolved_filepath` is set to the explicit path.
3. Proceed to read and inject the content.

### Loading system prompt via user/system templates
1. If no explicit path is found, check if `system_templates_dir` is set via `ProgramConfig`.
2. If not set, default `system_templates_dir` to `<root>/system/system-prompt`.
3. Construct and check the `user_filepath` (`<root>/user/system-prompt/<name>.md`). If found, set `resolved_filepath`.
4. If still no path, construct and check the `system_filepath_in_templates` (`<system_templates_dir>/<name>.md`). If found, set `resolved_filepath`.

### Loading system prompt via built-in default
1. If `resolved_filepath` is still null and `system_file_setting` is exactly "default" (case-insensitive), construct the path to the built-in default (`<root>/assets/templates/system/system-prompt/default.md`).
2. If this path exists, set `resolved_filepath`.

### Finalization and Injection
1. If `resolved_filepath` exists, read the file content using `func.read_file()`.
2. If the content is empty AND `system_file_setting` was "default", use `DEFAULT_SYSTEM_PROMPT`.
3. If no path was resolved, log a warning and proceed with empty content.
4. Instantiate `TemplateInjection` with the content and call `replace_system_template()` to get the final result.

## Changing it
### Changing the default system prompt text
1. Modify the `DEFAULT_SYSTEM_PROMPT` constant at the top of the file.
2. This change affects the fallback when the "default" setting points to an empty file.

### Changing the system templates directory default
1. Locate the line where `system_templates_dir` is defaulted if not found in config.
2. Update the hardcoded path `os.path.join(func.get_root_directory(), "system", "system-prompt")` to the desired new default path.

## Contracts & pitfalls
- The search order is strictly: Explicit Path $\rightarrow$ User Templates $\rightarrow$ System Templates $\rightarrow$ Built-in Default.
- If `system_file_setting` is not provided, no prompt is loaded, and a warning is logged.
- If the resolved file content is empty and the setting was "default", the hardcoded `DEFAULT_SYSTEM_PROMPT` is used as a final safety net.
- The file extension `.md` is appended if it is missing from `system_file_setting` when checking user/system templates.

## Configuration
ProgramSetting.PATHS_SYSTEM_TEMPLATES: Controls the directory path used for system templates. Defaults to being derived from the configuration if not explicitly set.
