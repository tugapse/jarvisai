# Direct Execution Handler (`ai/direct.py`)

This file is responsible for executing a single, direct query against a specified Language Model (LLM), managing output streaming, logging, and UI interaction.

## Look here to
- How do I execute a single LLM request while streaming the output to the console?
- Where should I modify the logic for sanitizing tokens before they are displayed or logged?
- How can I ensure the LLM output is saved to a specific file path during execution?
- What controls the display of the thinking animation during the LLM call?
- How do I pass image paths along with the user input to the LLM?

## Not here
- Defining the structure or interface of the LLM itself: handled by [ai/core/llms/base_llm.md].
- Managing the overall application configuration loading: handled by [ai/config.md].
- The specific logic for tool execution or registry lookup: handled by [ai/tools/tool_registry.md].
- The UI components like the printer or handler: managed via [ai/services/ui_orchestrator.md].

## How it works
### Direct LLM Query Flow
1. `ask` is called, initializing timing and loading `ProgramConfig` and `UIOrchestrator`.
2. `UIOrchestrator` is initialized, and the `ThinkingAnimationHandler` is configured based on `hide_think_anim`.
3. `input_message` is converted into a list of `ChatRoles` messages if it is a string.
4. If `write_to_file` is true, the target directory is created, and the output file is cleared using `func.write_to_file`.
5. `llm.chat` is called with the messages (and images if provided), returning a stream or a full response.
6. The response is iterated token by token. For each raw token:
    a. The token is sanitized using `_sanitize_token` and converted to text via `ToolRegistry.as_text`.
    b. If `on_token` is provided, the callback is executed.
    c. `handler.process_token_chain` determines display status and content.
    d. If `print_output` is true, the content is printed via `printer.process_and_print`.
    e. If file writing is enabled, the content is appended to the output file.
7. After iteration, `printer.flush_buffers()` is called, and execution time statistics are logged.

## Changing it
### Modifying Token Sanitization Rules
1. Locate the `_sanitize_token` function in `ai/direct.py`.
2. Adjust the regular expression or the `unicodedata.normalize` call to change character handling.
3. Verify that changes do not break compatibility with `ToolRegistry.as_text` output.

### Changing File Writing Behavior
1. Modify the conditional block checking `write_to_file` and `output_filename` within `ask`.
2. If changing append mode, update the call to `func.write_to_file` to use a different `func.FILE_MODE_APPEND` constant.
3. Ensure the `finally` block correctly handles timing regardless of file I/O success.

## Contracts & pitfalls
- The `input_message` must be either a `str` or a `List[Dict[str, str]]` for correct message construction.
- The `llm.chat` method must return an iterable sequence of tokens/actions when `stream=True`.
- The `on_token` callback must handle potential exceptions internally, as failure there is logged but does not halt the main LLM loop.
- The `ToolRegistry.as_text` function is assumed to correctly convert tool action dictionaries into displayable text.

## Configuration
No configuration.
