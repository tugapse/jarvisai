## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| PromptLoader | [services/prompt_loader.py](/services/prompt_loader.py) |

This component is responsible for managing the lifecycle of system prompts used in AI interactions. Its primary function is to locate, read, and process the content of a system prompt, ensuring that the correct prompt is loaded based on configuration settings, explicit file paths, or built-in defaults.

It acts as a critical service layer component within the application architecture. It interfaces with configuration objects like [ai.config.ProgramConfig](/ai/config.md) and utilizes template injection logic from [ai.core.template_injection.TemplateInjection](/ai/core/template_injection.md) to finalize the prompt before it enters the main AI pipeline.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `PromptLoader.load_system_prompt` | Static Method | Reads and processes the content of a system prompt file. Attempts to load from explicit path, user templates directory, system templates directory, or a built-in default. Returns the processed and template-injected system prompt content. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The method follows a strict cascading search pattern for the system prompt file: 1. Explicit path check. 2. User-specific template path (`<root>/user/system-prompt/<name>.md`). 3. Global system templates directory (`<root>/system/system-prompt`). 4. A hardcoded repository asset path if the setting is "default". If a file is found, its content is read and then passed through `TemplateInjection` to replace any internal templates.
- **Side Effects:** Reads from the filesystem (`os.path.exists`, `os.path.isfile`, `func.read_file`). Logs status and warnings via `func.log`.
- **Error Handling:** If no file is found at any location, it logs a warning. If the setting is "default" and the file is empty or not found, it falls back to the `DEFAULT_SYSTEM_PROMPT` constant. If no setting is provided, it logs a warning and proceeds with an empty prompt.

## 4. Dependencies & Configuration
**Environment & Configuration:**
- No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `os`, `pathlib`, `typing`
- **Internal:** [ai.functions](/ai/functions.md), [ai.config.ProgramConfig](/ai/config.md), [ai.config.ProgramSetting](/ai/config.md), [ai.core.template_injection.TemplateInjection](/ai/core/template_injection.md)