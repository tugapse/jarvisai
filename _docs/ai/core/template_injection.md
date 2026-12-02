## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| TemplateInjection | [/ai/core/template_injection.py](/ai/core/template_injection.py) |

This component is responsible for dynamically injecting predefined content templates into a base system prompt string. Its primary responsibility is to read specific template files, identified by keys and values stored in the program's configuration, and substitute corresponding placeholders within the main system template.

This class serves as a critical utility within the application's prompt construction pipeline. It relies on the configuration provided by [ProgramConfig](/ai/config.md) to determine which templates to load and how to perform the substitution, fitting into the service layer responsible for prompt finalization before execution.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `TemplateInjection` | Class | Handles injection of templates into the system prompt. |
| `replace_system_template()` | Method | Replaces placeholders in the system template with injected content retrieved from configuration. Returns the modified string. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The `replace_system_template` method retrieves a list of injection definitions from the current `ProgramConfig`. It then iterates over these definitions, using the `_load_injection_template` helper to fetch the content of the specified template file. The content is subsequently used to replace placeholders (keys) in the `self.system_template`.
- **Side Effects:** Reads from the filesystem via `os.path.exists` and `func.read_file` to load template content.
- **Error Handling:** If `os.path.exists(filepath)` returns false during template loading, the method gracefully returns an empty string for that injection, preventing a crash.

## 4. Dependencies & Configuration
**Environment & Configuration:**
- No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `os`
- **Internal:** [ProgramConfig](/ai/config.md), [ProgramSetting](/ai/config.md), [ai.functions](/ai/functions.md)
