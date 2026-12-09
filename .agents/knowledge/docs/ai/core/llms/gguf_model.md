# GGUFImageLLM (`src/ai/core/llms/gguf_model.py`)

This file implements the LLM interface using `llama-cpp` bindings for loading and running GGUF models, handling both text and vision inputs.

## Look here to
- How to configure the `gpu_headroom_mb` setting to prevent generation crashes due to memory exhaustion.
- Where to modify the default sampling penalties (`presence_penalty`, `frequency_penalty`, `repeat_penalty`).
- How to enable or disable vision support by providing an `mmproj_filename` during initialization.
- How to intercept tool calls during streaming inference by modifying the sentinel handling logic.
- Where to find the logic for downloading GGUF files from Hugging Face Hub.

## Not here
- The core LLM interface definition: defined in [ai/core/llms/base_llm.md](/ai/core/llms/base_llm.md).
- The mechanism for managing concurrent access to the model: handled by [ai/core/llms/generation_slot.md](/ai/core/llms/generation_slot.md).
- The definition of GPU memory error types: located in [ai/core/llms/load_errors.md](/ai/core/llms/load_errors.md).

## How it works
### Model Initialization Flow
1. `GGUFImageLLM.__init__` sets up configuration, including reading penalties via `config_penalties` and setting up the stop list.
2. `_load_llm_params` attempts to locate the GGUF file locally; if missing, it downloads it using `hf_hub_download`.
3. If `mmproj_filename` is present, `_load_vision_handler` is called to create a vision handler.
4. The model is loaded into `self.llama_model` within a lock, and `_check_gpu_headroom` verifies memory availability, raising `GpuMemoryError` if headroom is insufficient.
5. `_apply_template_kwargs` wraps the Llama chat handler to inject template variables if present.

### Streaming Inference Flow
1. `chat` initiates the process, ensuring the system prompt is refreshed and images are attached if provided.
2. If `stream=True`, `_stream_chat` starts a background thread targeting `_generate_in_thread`.
3. `_generate_in_thread` acquires the shared memory lock, calls `self.llama_model.create_chat_completion(stream=True)`, and iterates over chunks.
4. For each chunk, `handle_sentinel` checks for tool calls; if found, the stream breaks, and the tool name is triggered via `self.trigger("tool_detected", ...)`.
5. Tokens are yielded via the output queue until the stream ends or a stop condition is met.

### Synchronous Inference Flow
1. `chat` calls `_sync_chat` when `stream=False`.
2. `_sync_chat` acquires the shared memory lock and calls `self.llama_model.create_chat_completion(stream=False)`.
3. The resulting text is parsed for tool actions using `ToolRegistry.parse_manual_tags`.
4. The result (text or tool action) is returned directly.

## Changing it
### Adjusting GPU Memory Safety Margin
1. Modify the `GPU_HEADROOM_MB` class attribute in `GGUFImageLLM` to change the required free memory buffer.
2. If the memory check logic needs to be bypassed for specific loads, modify the conditional check inside `_check_gpu_headroom`.

### Modifying Tokenization/Prompt Counting
1. Update the logic within `get_message_tokens` if the tokenization method needs to change (e.g., switching from UTF-8 encoding).
2. Adjust the fallback calculation in `get_message_tokens` if tokenization fails.

### Changing Default Generation Parameters
1. Modify the default values within the `self.options` dictionary initialization in `__init__` (e.g., changing default `temperature` or `max_new_tokens`).
2. To change the default penalties, modify the `PENALTY_KEYS` tuple and update the default values in `__init__`.

## Contracts & pitfalls
- The `_shared_mem_lock` must be held whenever `self.llama_model` is accessed or modified to prevent race conditions between threads.
- If `_check_gpu_headroom` raises `GpuMemoryError`, the caller must handle the exception and retry the load with fewer GPU layers to free up memory.
- The `_generate_in_thread` relies on `self.stop_generation_event` being set correctly to terminate gracefully; failure to clear it in `finally` can lead to hangs.
- The `chat` method performs a deep copy of input messages (`safe_messages = [m.copy() for m in messages]`) to protect the caller's history integrity.

## Configuration
No configuration.
