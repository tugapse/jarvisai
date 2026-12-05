# Base Model (`ai/core/llms/base_llm.py`)

Provides abstract base classes (`BaseModel`, `ModelParams`, `TokenCountInfo`) for managing LLM inference state, system prompt enrichment, token tracking metrics, PyTorch CUDA initialization, streaming tool call interception, and image base64 formatting.

## Look here to
- modify default context window, sampler, or generation parameters for LLM execution
- change how runtime system context (time, OS metadata) is formatted and injected into prompt history
- adjust streaming sentinel triggers (`____`, `<|`) used to intercept raw tool execution tags
- update GPU VRAM cleanup, PyTorch CUDA detection, or thread shutdown logic
- update image conversion into data URLs for vision-capable models

## Not here
- backend-specific model loading or inference logic: implemented by specific subclasses (e.g. GGUF, API providers)
- tool tag string parsing: handled by [ToolRegistry](/ai/tools/tool_registry.md)
- backend backend enum definitions: defined in [InferenceBackend](/ai/entities/model_enums.md)

## How it works
### Enriching system prompts
1. Calling `check_system_prompt(messages)` fetches current host environment details (time, OS) via [functions.py](/ai/functions.md).
2. Concatenates system metadata with `system_prompt` and prepends it to the messages list as a system message.
3. If `override_system_by_user_template` is active, re-labels system messages to role `user` while preserving `original_role = "system"`.

### Intercepting tool tags in output streams
1. Streamed chunks enter `handle_sentinel(content, is_intercepting, sentinel_buffer)`.
2. If `intercept_tools` is `False`, returns content immediately without buffering.
3. If not currently intercepting, checks `TRIGGER_PREFIXES` (`____`, `<|`) across content and buffer. If matched, sets `is_intercepting = True`; otherwise retains a 3-character tail for split-boundary detection.
4. While intercepting, passes accumulated buffer to `ToolRegistry.parse_manual_tags` in [ToolRegistry](/ai/tools/tool_registry.md) to extract actions.

### Tokenizing message input
1. `_prepare_input(messages)` verifies `tokenizer` is assigned, raising a `ValueError` if missing.
2. Ensures a system message exists.
3. Applies `tokenizer.apply_chat_template` if supported, or formats messages as a plain text string ending with `Jarvis Ai:`.
4. Returns PyTorch tensor representations of the prompt.

## Changing it
### Adding a new default LLM generation parameter
1. Add the parameter name and default value to `ModelParams.__init__`.
2. Verify `ModelParams.to_dict()` properly includes non-`None` values.
3. Update subclasses consuming `ModelParams` to process the new configuration key.

### Adding stream sentinel triggers for tool call interception
1. Add new string prefixes to `TRIGGER_PREFIXES` in `BaseModel.handle_sentinel`.
2. Ensure the parser in [ToolRegistry](/ai/tools/tool_registry.md) handles the matching tag syntax.

## Contracts & pitfalls
- `handle_sentinel` retains the last 3 characters of `sentinel_buffer + content` across chunk frames to detect trigger prefixes split across stream boundaries.
- `intercept_tools` must be set to `False` for agent calls to prevent content containing `____` from cutting stream delivery prematurely.
- `_prepare_input` requires `self.tokenizer` to be set before invocation.
- `clean_cache` invokes `torch.cuda.empty_cache()` only if `inference_device` is set to `InferenceBackend.GPU_CUDA`.

## Configuration
- `ProgramSetting.HIL_TOOLS`: Config key read from [ProgramConfig](/ai/config.md) during model initialization to populate `HIL_TOOLS`.
