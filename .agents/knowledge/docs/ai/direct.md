# Direct Execution Handler (`src/ai/direct.py`)

This file manages the execution of a single, direct query against a specified Language Model, handling streaming, output logging, and UI interaction.

## Look here to
- How to execute a single LLM request with streaming enabled?
- Where is the logic for sanitizing tokens before they are displayed or logged?
- How to configure writing the LLM output to a specific file path?
- What controls the display of the thinking animation during processing?
- How to pass a list of messages instead of a single string prompt?

## Not here
- The definition of the LLM interface: see [ai/core/llms/base_llm.md](/ai/core/llms/base_llm.md).
- The structure of chat roles: see [ai/chat/chat.md](/ai/chat/chat.md).
- The UI components like the printer or handler: see [ai/services/ui_orchestrator.md](/ai/services/ui_orchestrator.md).

## How it works
### Direct Query Execution Flow
1. `ask` is called, retrieving the current configuration via `ProgramConfig.get_current()` or `ProgramConfig.load()`.
2. `UIOrchestrator` is initialized, and the `ThinkingAnimationHandler` is configured based on `hide_think_anim`.
3. The `input_message` is converted to a list of `ChatRoles` messages if it is a string.
4. If `write_to_file` is true, the target directory is created, and the output file is cleared using `func.write_to_file`.
5. `llm.chat` is called, which returns either a full response (if `stream=False`) or an iterable of tokens (if `stream=True`).
6. The response is iterated over; for each `raw_token`, it is sanitized using `_sanitize_token` and converted to text via `ToolRegistry.as_text`.
7. The `on_token` callback is executed if provided.
8. `handler.process_token_chain` determines if the token should be displayed (`display_to_user`).
9. If display is true, the content is printed via `printer.process_and_print` (if `print_output` is true) and appended to the file (if `write_to_file` is true).
10. Buffers are flushed, and execution time metrics are logged in the `finally` block.

### Full Response Execution Flow (Non-streaming)
1. The flow follows steps 1-4 above.
2. `llm.chat` is called with `stream=False`, resulting in a single output object.
3. This single output object is wrapped into a list of tokens.
4. The loop processes this single token as described in the streaming flow (steps 6-10).

## Changing it
### Modifying Token Sanitization Rules
1. Modify the regular expression or Unicode normalization method within `_sanitize_token` to alter character filtering.
2. Ensure that any downstream consumers relying on the token format are aware of the change.

### Changing File Writing Behavior
1. Adjust the logic within `ask` where `func.write_to_file` is called to change the file mode or append behavior.
2. Verify that `func.FILE_MODE_APPEND` is correctly used if appending is desired.

## Contracts & pitfalls
- The `llm.chat` method must return either a string/dict (for non-streaming) or an iterable of tokens/actions (for streaming).
- The `_sanitize_token` function assumes that non-ASCII characters (accents, emoji) should be preserved, while control characters are removed.
- The `on_token` callback must handle exceptions internally, as failure there only logs a debug message and does not halt the main process.
- The execution time logging relies on `func.format_execution_time` correctly interpreting `start_time` and `first_token_time`.

## Configuration
No configuration.
