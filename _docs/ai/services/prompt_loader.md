## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| PromptLoader | [ai/services/prompt_loader.py](/ai/services/prompt_loader.py) |

This component is responsible for managing the lifecycle of system prompts used by the AI interaction pipeline. Its primary function is to locate, read, and process the content of a system prompt file, resolving potential paths from explicit configuration settings, user-defined directories, or built-in defaults. It ensures that a usable prompt string is available for subsequent processing.

The `PromptLoader` class acts as a specialized service layer within the application architecture. It interfaces with configuration settings provided by [ai/config.md] to determine search paths and relies on utilities from [ai/functions.md] for file I/O and logging. Finally, it utilizes [ai/core/template_injection.md] to perform necessary template substitutions on the loaded content.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `PromptLoader.load_system_prompt` | Static Method | Reads and processes the content of a system prompt file. Attempts to load from explicit path, user templates, system templates, or a built-in default. Returns the processed and template-injected prompt content. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The method employs a prioritized search algorithm: first checking the explicit path provided; if that fails, it checks the user-specific template directory; if that fails, it checks the configured system templates directory; finally, if the setting is "default", it falls back to a hardcoded repository asset path. The loaded content is then passed through `TemplateInjection` for final processing.
- **Side Effects:** Reads from the filesystem (checking existence and reading files) and interacts with the logging system via `func.log` and `func.debug`.
- **Error Handling:** If the prompt file is not found at any location, a warning is logged. If the loaded content is empty, a fallback to `DEFAULT_SYSTEM_PROMPT` occurs if the setting was "default".

## 4. Dependencies & Configuration
**Environment & Configuration:**
- No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `os`, `pathlib`, `typing`
- **Internal:** [ai/functions.md], [ai/config.md], [ai/core/template_injection.md]
