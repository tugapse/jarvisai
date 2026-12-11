# HandlerManager (`src/ai/extras/handler_manager.py`)

This file manages the pipeline for processing tokens, specifically focusing on distinguishing between actual user output and internal "thinking" states using the `ThinkingAnimationHandler`.

## Look here to
- How do I configure the display mode (e.g., "progressbar") for thinking states?
- Where is the logic to decide if an incoming token is part of a thought process?
- How can I change the visual behavior (animation vs. none) during token processing?
- What is the return signature when `process_token_chain` is called?

## Not here
- The specific implementation details of logging thinking states are in [ai/extras/thinking_log_manager.md](/ai/extras/thinking_log_manager.md).
- The core logic for parsing thinking tokens resides in [ai/extras/think_parser.md](/ai/extras/think_parser.md).
- General AI initialization context is in [ai/__init__.md](/ai/__init__.md).

## How it works
### Processing a token chain
1. `HandlerManager` is initialized with a `ThinkingLogManager` and display settings.
2. `process_token_chain` receives an `initial_token`.
3. The `self.thinking_handler.process_token_and_thinking_state(initial_token)` method is called, which returns `is_thinking` and `content_from_thinking_handler`.
4. If `is_thinking` is True, the function immediately returns `(False, "", None)`, suppressing output.
5. If `is_thinking` is False, the function returns `(True, content_from_thinking_handler, None)`, indicating real output.

## Changing it
### Modifying thinking display behavior
1. Update the `show_thinking_animation` or `thinking_mode` parameter during `HandlerManager` instantiation.
2. Ensure the `ThinkingAnimationHandler` constructor in [ai/extras/think_parser.md](/ai/extras/think_parser.md) correctly accepts and uses these new parameters.

## Contracts & pitfalls
- The `process_token_chain` method always returns `None` for the third element, `file_content_saved`, regardless of the input token.
- The `HandlerManager` strictly focuses on the Thinking/Animation state; other pipeline stages are external.
- If `is_thinking` is True, the returned content string is always empty (`""`).

## Configuration
No configuration.
