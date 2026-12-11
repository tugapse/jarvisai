# PromptLoader (`src/ai/services/prompt_loader.py`)

This file manages locating, reading, and injecting system prompts into the AI interaction pipeline by checking explicit paths, configuration directories, and built-in defaults.

## Look here to
- How to change the search order for system prompt files (explicit path vs. user vs. templates vs. default).
- Where to modify the default system prompt string if all files fail to load.
- How to ensure a system prompt is loaded when `system_file_setting` is provided but no file exists.
- How to alter the default system templates directory path.

## Not here
- The definition of the `ProgramConfig` structure: see [ai/config.md](/ai/config.md).
- The logic for template replacement itself: see [ai/core/template_injection.md](/ai/core/template_injection.md).
- The root directory resolution logic: see [ai/functions.md](/ai/functions.md).

## How it works
### Loading System Prompt from Explicit Path
1. Check if `system_file_setting` is provided and if `os.path.exists(system_file_setting)` is true.
2. If true, `resolved_filepath` is set to the explicit path.
3. If false, proceed to check user and template directories.

### Loading System Prompt from User/Templates/Default
1. If no explicit path is found, determine `system_templates_dir` using `config.get(ProgramSetting.PATHS_SYSTEM_TEMPLATES)` or defaulting to `<root>/system/system-prompt`.
2. Attempt to resolve path in user templates: `<root>/user/system-prompt/<name>.md`.
3. If not found, attempt to resolve path in system templates directory: `<system_templates_dir>/<name>.md`.
4. If still not resolved and `system_file_setting` is "default", attempt to resolve the built-in default path: `<root>/assets/templates/system/system-prompt/default.md`.
5. If a `resolved_filepath` is found, read content using `func.read_file(resolved_filepath)`.
6. If content is empty and the setting was "default", use `DEFAULT_SYSTEM_PROMPT`.
7. If no path is resolved, log a warning and proceed with empty content.
8. Finally, instantiate `TemplateInjection(system_prompt_content)` and return the result of `injection_template.replace_system_template()`.

## Changing it
### Changing the Default System Prompt
1. Modify the `DEFAULT_SYSTEM_PROMPT` constant at the top of the file.
2. This change affects the fallback when the "default" setting loads an empty file.

### Altering Template Search Paths
1. Modify the logic within `load_system_prompt` where `system_templates_dir` is defaulted if not present in `config`.
2. Ensure the default path construction uses `func.get_root_directory()` correctly.

## Contracts & pitfalls
- If `system_file_setting` is not provided, no prompt is loaded, and a warning is logged.
- If `system_file_setting` is provided but no file is found at any location, a warning is logged, and the process continues with no system prompt.
- If the file found (especially the built-in default) is empty, and the setting was "default", the hardcoded `DEFAULT_SYSTEM_PROMPT` is used.
- The final output relies on `TemplateInjection` successfully replacing templates within the loaded content.

## Configuration
ProgramSetting.PATHS_SYSTEM_TEMPLATES: Controls the directory path used for system templates. Default is derived internally if not set in `ProgramConfig`.
