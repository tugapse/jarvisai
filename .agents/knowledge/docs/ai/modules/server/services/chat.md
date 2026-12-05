# ChatService (`src/ai/modules/server/services/chat.py`)

This file orchestrates the entire chat interaction lifecycle, managing session routing, model acquisition via `BrainHub`, message formatting, and executing either streaming or synchronous LLM responses.

## Look here to
- How to change the session folder logic when routing requests between web and CLI sessions.
- Where to modify the logic for resolving system prompts from templates or files.
- How to implement custom logic when a model is busy during acquisition (`ON_BUSY_WAIT`).
- Where to adjust the parameters passed to the LLM engine for streaming vs. non-streaming responses.
- How to handle image decoding from base64 Data URLs before passing them to the LLM.

## Not here
- The definition of the `BrainHub` or its internal state management ([ai/modules/server/brain_hub.md](/ai/modules/server/brain_hub.md)).
- The structure of the input request object ([ai/modules/server/schemas.md](/ai/modules/server/schemas.md)).
- The specific implementation of model loading errors ([ai/modules/server/exceptions.md](/ai/modules/server/exceptions.md)).
- The mechanism for CLI session history migration ([src/ai/modules/server/services/chat.py](/src/ai/modules/server/services/chat.py)).

## How it works
### Main Chat Completion Flow (Streaming)
1. `ChatService.chat_completion` receives the request and checks if `BrainHub` is initialized.
2. `ChatSessionRouter.build_session_path` determines the `session_dir` and `session_file` based on `request.session_folder`.
3. `ChatSessionRouter.route_memory` directs memory context to the session file via `BrainHub`.
4. `ChatService._resolve_brain` acquires a `ModelLease` from `BrainHub`, potentially blocking until the model is available.
5. `ChatService._complete` formats messages using `ChatMessageFormatter` and decodes images if present.
6. If `request.stream` is True, `ChatResponseHandler.stream_response` is called.
7. `stream_response` runs the LLM in a worker thread via `asyncio.to_thread`, yielding SSE chunks as they arrive, and saves the final response to history upon completion.

### Main Chat Completion Flow (Non-Streaming)
1. `ChatService.chat_completion` proceeds similarly to the streaming flow until the response handler is called.
2. If `request.stream` is False, `ChatResponseHandler.non_stream_response` is called.
3. `non_stream_response` calls the LLM synchronously via `self.brain_hub.orchestrator.llm.chat(..., stream=False)`.
4. The resulting text or action dict is processed, saved to history, and returned as a standard dictionary response.

### Session Path Resolution Flow
1. `ChatSessionRouter.build_session_path` checks `request.session_folder`. If it matches `CLI_SESSION_FOLDER`, it uses `cli_root_dir`; otherwise, it uses `session_root_dir` and appends the folder.
2. It creates the necessary directory structure (`os.makedirs(..., exist_ok=True)`).
3. It determines `target_session_id` from `request.session_id` or `config["ACTIVE_SESSION"]`.

## Changing it
### Modifying Session Folder Logic
1. Locate `ChatSessionRouter.build_session_path` in `src/ai/modules/server/services/chat.py`.
2. Adjust the conditional logic that checks `request.session_folder == CLI_SESSION_FOLDER` to alter how `session_dir` is set.
3. Ensure any downstream code relying on the resulting `session_dir` or `session_file` is updated if the path structure changes.

### Changing System Prompt Resolution Behavior
1. Modify `ChatService._resolve_system_prompt` in `src/ai/modules/server/services/chat.py`.
2. Alter the conditions under which `PromptLoader.load_system_prompt` is called or when the literal prompt text is returned.
3. If changing the fallback behavior, ensure the expected output format (string or None) is maintained for `ChatService._resolve_brain`.

## Contracts & pitfalls
- The `ModelLease` obtained from `BrainHub.acquire` MUST be released by the caller (or implicitly by the `with lease:` block) when generation finishes or fails, unless `lease.detached` is set during cancellation.
- `ChatService._complete` relies on `self.brain_hub.current_model_id` being accurate immediately after `_resolve_brain` returns.
- `ChatSessionRouter.build_session_path` assumes that if `request.session_folder` is present but not `CLI_SESSION_FOLDER`, it is a valid subdirectory within `session_root_dir`.
- `ChatService._decode_images` requires the LLM to support vision (`llm.supports_vision`) or it raises a 400 error.

## Configuration
No configuration.
