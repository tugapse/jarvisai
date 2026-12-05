# TemplateInjection (`src/ai/core/template_injection.py`)

This file manages the process of injecting dynamic content from external template files into a base system prompt string.

## Look here to
- How to modify the base system template string before injection occurs
- Where to change the directory path used for loading injection templates
- How to alter the logic for replacing placeholders in the system template
- What to do if a specific template file cannot be found during injection
- How to configure which templates are used for injection via `INJECT_TEMPLATES`

## Not here
- The definition of the base system template string itself (it is passed into `__init__`)
- The specific content of the template files (they are read from disk)
- The structure of the `ProgramConfig` object (see [ai/config.md](/ai/config.md))

## How it works
### Replacing System Template
1. `TemplateInjection` is initialized with a `system_template` string.
2. `replace_system_template` retrieves the list of template injections from `ProgramConfig.get_current().config.get("INJECT_TEMPLATES",[])`.
3. It iterates over each injection dictionary (`inj`).
4. For each injection, it calls `_load_injection_template` using the template's "value" to get the content.
5. The `replaced_text` is updated by calling `replaced_text.replace(inj.get("key"), template)` for every injection.
6. The final modified string is returned.

### Loading Injection Template
1. `_load_injection_template` retrieves the injection templates directory path using `ProgramConfig.get_current().get(ProgramSetting.PATHS_INJECT_TEMPLATES)`.
2. It constructs the full `filepath` by joining the directory with the template name, ensuring the extension is `.md`.
3. It checks if `os.path.exists(filepath)`.
4. If the file exists, `func.read_file(filepath)` is called to return the content; otherwise, an empty string is returned.

## Changing it
### Changing the Template Directory Path
1. Modify the value associated with `ProgramSetting.PATHS_INJECT_TEMPLATES` in the configuration.
2. Ensure the new path is accessible by the process running the code.

### Altering Placeholder Replacement Logic
1. Modify the loop within `replace_system_template` to change how `replaced_text` is updated.
2. If the replacement logic needs to be conditional, the logic must be implemented within `replace_system_template`.

## Contracts & pitfalls
- The key used for replacement (`inj.get("key")`) must exactly match a placeholder in the `system_template`.
- The template file name provided in the configuration must be loadable by appending `.md` if it doesn't already have it, as handled by `_load_injection_template`.
- The system relies on `ProgramConfig.get_current()` being correctly initialized and available when `replace_system_template` is called.

## Configuration
- `INJECT_TEMPLATES`: A list within the program configuration that dictates which templates to load, expected to contain objects/dictionaries with "key" and "value".
- `ProgramSetting.PATHS_INJECT_TEMPLATES`: Controls the directory path from which injection templates are loaded; defaults to whatever is set in the program configuration.
