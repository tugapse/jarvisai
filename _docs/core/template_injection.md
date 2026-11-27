## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| TemplateInjection | [core/template_injection.py](/core/template_injection.py) |

This component is designed to manage and execute the process of template injection into a base system prompt. Its primary responsibility is to dynamically replace placeholders within a predefined system template string using content loaded from external template files specified in the application's configuration.

It functions as a critical service layer component within the application's prompting pipeline. It relies on configuration data retrieved from [ai.config.ProgramConfig](/ai/config.md) to determine which templates to load and how to perform the substitutions, ensuring the final prompt is contextually rich before being passed to an AI model.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| TemplateInjection | Class | Handles injection of templates into the system prompt. |
| replace_system_template | Method | Replaces placeholders in the system template with injected content by iterating over configured injections. Returns the modified system template string. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The `replace_system_template` method retrieves a list of injection configurations from `ProgramConfig`. It then iterates through this list, calling `_load_injection_template` for each entry to fetch the file content. The retrieved content is subsequently used to replace specific keys within the initial `system_template` string. The private method `_load_injection_template` constructs a file path using the configured injection directory and ensures the file extension is `.md` before attempting to read it.
- **Side Effects:** Reads from the filesystem via `os.path.exists` and `func.read_file`. It also reads configuration state from `ProgramConfig`.
- **Error Handling:** If `os.path.exists(filepath)` returns false in `_load_injection_template`, the method gracefully returns an empty string (`""`) instead of raising a FileNotFoundError.

## 4. Dependencies & Configuration
**Environment & Configuration:**
- No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `os`
- **Internal:** [ai.config.ProgramConfig](/ai/config.md), [ai.config.ProgramSetting](/ai/config.md), [ai.functions](/ai/functions.md)