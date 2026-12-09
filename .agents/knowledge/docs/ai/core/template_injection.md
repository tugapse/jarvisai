# TemplateInjection (`src/ai/core/template_injection.py`)

This file manages the process of injecting dynamic content from external template files into a base system prompt string.

## Look here to
- How to modify the base system template string before injection occurs
- Where to configure the list of templates to inject via `INJECT_TEMPLATES`
- How to change the directory path used for locating injection templates
- How to alter the file extension logic when loading templates
- How to change the base system template string passed during initialization

## Not here
- The definition of the base system template string itself (passed during initialization)
- The mechanism for reading files (handled by `ai.functions.read_file`)
- The structure of the program configuration object (`ai.config.ProgramConfig`)

## How it works
### Applying system template injections
1. `TemplateInjection` is initialized with a `system_template` string.
2. `replace_system_template` retrieves the list of injection definitions from `ProgramConfig.get_current().config.get("INJECT_TEMPLATES",[])`.
3. It iterates over each injection definition (`inj`).
4. For each `inj`, it calls `_load_injection_template` using the template's "value" to fetch the content.
5. The `replaced_text` is updated by replacing the key (`inj.get("key")`) in the current text with the loaded template content.
6. The final modified string is returned.

### Loading an injection template
1. `_load_injection_template` retrieves the configured injection templates directory using `ProgramConfig.get_current().get(ProgramSetting.PATHS_INJECT_TEMPLATES)`.
2. It constructs the full `filepath` by joining the directory with the template name, ensuring the extension is `.md` (by stripping existing `.md` if present).
3. It checks if `filepath` exists using `os.path.exists(filepath)`.
4. If it exists, `func.read_file(filepath)` is called to return the content; otherwise, an empty string is returned.

## Changing it
### Modifying the template directory path
1. Update the desired path in the configuration that controls `ProgramSetting.PATHS_INJECT_TEMPLATES` (likely in `ai/config.py`).
2. Verify that the new path is accessible by the process.

### Changing the template loading logic
1. Modify `_load_injection_template` to change how `filepath` is constructed, specifically around `template_name.replace(".md","")+".md"`.
2. Ensure any necessary path manipulation libraries are available or update imports if changing from `os.path.join`.

## Contracts & pitfalls
- The system relies on `ProgramConfig.get_current().config.get("INJECT_TEMPLATES",[])` existing and containing dictionaries with "key" and "value".
- The template loading assumes the template name provided in the configuration should always result in a file ending in `.md`.
- If `os.path.exists(filepath)` is false, the template content defaults to an empty string, meaning the placeholder will remain unreplaced.

## Configuration
- `INJECT_TEMPLATES`: A list within the program configuration that dictates which templates to inject. Each item must contain "key" (the placeholder to replace) and "value" (the template name).
- `ProgramSetting.PATHS_INJECT_TEMPLATES`: Controls the base directory from which injection templates are loaded.
