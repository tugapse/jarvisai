# ChatService (`src/ai/modules/server/services/chat.py`)

This file orchestrates the entire chat interaction lifecycle, managing session routing, model acquisition, message formatting, and executing the final LLM response either as a stream or synchronously.

## Look here to
- How to change the session folder logic between web and CLI clients in `ChatSessionRouter`?
- Where to modify the logic for resolving system prompts from templates or files?
- How to implement custom logic when acquiring a `ModelLease` to handle busy states?
- What are the steps to change the default behavior when an LLM is not initialized during a request?
- How to adjust the sampling parameters (`temperature`, `top_p`, `top_k`) passed to the LLM?

## Not here
- The definition of the request payload structure: defined in [ai/modules/server/schemas.md](/ai/modules/server/schemas.md).
- The core logic for model acquisition and resource management: handled by [ai/modules/server/brain_hub.md](/ai/modules/server/brain_hub.md).
- The mechanism for handling fallback notices from the relay: detailed in [ai/modules/server/relay_fallback.md](/ai/modules/server/relay_fallback.md).

## How it works
### Main Chat Completion Flow (Streaming)
1. `chat_completion` receives `ChatCompletionRequest`.
2. `_ensure_no_agent_run` checks for active agents.
3. `session_router.build_session_path` determines the session directory and file path.
4. `session_router.route_memory` directs memory context to the session file via `BrainHub`.
5. `_resolve_brain` acquires a `ModelLease` by calling `brain_hub.acquire`, which blocks if the model is busy (using `ON_BUSY_WAIT`).
6. `_complete` formats messages using `ChatMessageFormatter` and decodes images via `_decode_images`.
7. If `request.stream` is True, `response_handler.stream_response` is called.
8. `stream_response` runs the LLM in a worker thread via `in_context` and yields SSE chunks, saving the final response to history upon completion.

### Main Chat Completion Flow (Non-Streaming)
1. `chat_completion` receives `ChatCompletionRequest`.
2. Steps 1-5 are identical to the streaming flow (session routing, memory routing, lease acquisition).
3. If `request.stream` is False, `_complete` calls `response_handler.non_stream_response`.
4. `non_stream_response` calls the LLM synchronously (`stream=False`), collects the full output, and saves it to history.
5. The result is returned as a dictionary.

## Changing it
### Modifying Session Folder Logic
1. Modify `ChatSessionRouter.build_session_path` to alter the condition checking `request.session_folder == CLI_SESSION_FOLDER`.
2. If the logic changes, ensure `cli_session_root` correctly calculates the new CLI path structure.

### Changing System Prompt Resolution Behavior
1. Modify `ChatService._resolve_system_prompt` to change the fallback behavior if `PromptLoader.load_system_prompt` returns empty content.
2. If you change how `PromptLoader` is called, ensure the configuration keys passed to it are correct.

### Changing Model Acquisition Wait Behavior
1. Modify `ChatService._resolve_brain` to change the `on_busy` parameter passed to `self.brain_hub.acquire`.
2. If you change the wait behavior, you may need to update how `ModelBusyError` is handled in the calling context.

## Contracts & pitfalls
- The `ModelLease` acquired in `_resolve_brain` MUST be released by the caller (`chat_completion` or `_complete`) upon successful completion or if an exception occurs, unless `lease.detached` is set.
- `ChatSessionRouter.build_session_path` assumes that if `request.session_folder` is `CLI_SESSION_FOLDER`, the session must be written to the CLI root path, regardless of the `session_root_dir`.
- `_decode_images` requires the loaded model to support vision (`llm.supports_vision`) or it raises a 400 error.
- The `_complete` method relies on `self.brain_hub.history` being mutable and accessible to store `model` and `system_prompt` metadata.

## Configuration
No configuration.
