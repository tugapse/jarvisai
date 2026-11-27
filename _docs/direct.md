## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| **ai/direct.py** | [/ai/direct.py](/ai/direct.py) |

This component serves as the primary execution wrapper for direct interaction with a Language Model (LLM). Its core responsibility is to manage the entire lifecycle of a single LLM query, from receiving the input prompt to processing and displaying the final output. It handles complex features such as streaming responses, logging, file persistence, and integrating with the application's UI layer.

Architecturally, this file acts as a high-level service controller. It orchestrates several other services—such as the [UIOrchestrator](/ai/services/ui_orchestrator.md), [BaseModel](/ai/core/llms/base_llm.md), and [ToolRegistry](/ai/tools/tool_registry.md)—to ensure the LLM interaction is robust, observable, and correctly presented to the user or saved to disk.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `_sanitize_token` | Function | Cleans and normalizes tokens by applying NFKC normalization and removing specific control characters, while preserving non-ASCII text. |
| `ask` | Function | Executes a single LLM request. It takes an LLM instance and input message, managing streaming, file writing, and token callbacks based on provided flags. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The `ask` function initializes the application state by loading configuration and setting up the UI orchestrator. It converts the input message (string or list) into the required message format. It then iterates over the tokens received from `llm.chat()`. For each token, it sanitizes it, invokes the optional `on_token` callback, processes the token chain via `handler.process_token_chain`, and conditionally prints or writes the content.
- **Side Effects:** Reads configuration via `ProgramConfig.get_current()` or `ProgramConfig.load()`. Writes to the filesystem if `write_to_file` is True, creating directories as necessary. Interacts with the console via `printer.process_and_print()`. Mutates external state by setting `ThinkingAnimationHandler.THINKING_PREFIX`.
- **Error Handling:** Catches `KeyboardInterrupt` to gracefully abort the task and logs the abortion. It includes internal `try...except` blocks to safely handle potential failures within the `on_token` callback.

## 4. Dependencies & Configuration
**Environment & Configuration:**
- `ProgramConfig` — Used to load or retrieve the current application configuration settings.

**Module Dependencies:**
- **Standard/External:** `os`, `re`, `unicodedata`, `time`, `typing`.
- **Internal:** [ai.functions](/ai/functions.md), [ai.color](/ai/color.md), [ai.core.llms.base_llm](/ai/core/llms/base_llm.md), [ai.tools.tool_registry](/ai/tools/tool_registry.md), [ai.chat.chat](/ai/chat/chat.md), [ai.config](/ai/config.md), [ai.services.ui_orchestrator](/ai/services/ui_orchestrator.md), [ai.extras.think_parser](/ai/extras/think_parser.md).