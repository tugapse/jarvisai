# HandlerManager (`src/ai/extras/handler_manager.py`)

This file manages the pipeline for processing tokens, specifically focusing on distinguishing between user-facing output and internal "thinking" states using `ThinkingAnimationHandler`.

## Look here to
- How to configure the display mode (e.g., "progressbar") for thinking states.
- Where to modify the logic that decides if a token is considered "thinking" versus "actual output".
- How to initialize the manager with a specific `ThinkingLogManager` instance.
- What the return values of `process_token_chain` signify for the calling pipeline.

## Not here
- The definition of the thinking progress modes: handled by [ai/extras/think_parser.md](/ai/extras/think_parser.md).
- The mechanism for logging thinking states: handled by [ai/extras/thinking_log_manager.md](/ai/extras/thinking_log_manager.md).
- The overall structure of the AI system: found in [ai/__init__.md](/ai/__init__.md).

## How it works
### Processing a Token Chain
1. `HandlerManager` is initialized, creating an instance of `ThinkingAnimationHandler` using provided `ThinkingLogManager` and display settings.
2. `process_token_chain` receives an `initial_token`.
3. `self.thinking_handler.process_token_and_thinking_state(initial_token)` is called to check the token against thinking logic.
4. If `is_thinking` is True, the function immediately returns `(False, "", None)`, suppressing output.
5. If `is_thinking` is False, the function returns `(True, content_from_thinking_handler, None)`, indicating real output.

## Changing it
### Modifying Thinking State Suppression
1. Locate `process_token_chain` in `src/ai/extras/handler_manager.py`.
2. Adjust the condition `if is_thinking:` to change when output is suppressed.
3. Ensure the return signature `(False, "", None)` matches the expected contract for suppressed output.

### Changing Display Configuration
1. Modify the `__init__` method signature in `src/ai/extras/handler_manager.py` to accept new display parameters.
2. Pass these new parameters down when instantiating `ThinkingAnimationHandler`.

## Contracts & pitfalls
- The return signature of `process_token_chain` must strictly be `Tuple[bool, str, Optional[str]]`.
- When `is_thinking` is True, the function *must* return `(False, "", None)` to suppress console output.
- The `ThinkingAnimationHandler` relies on the `ThinkingLogManager` to handle state persistence/logging.

## Configuration
No configuration.
