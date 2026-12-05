# GGUFImageLLM (`src/ai/core/llms/gguf_model.py`)

This file implements the LLM interface using `llama-cpp` bindings for loading and running GGUF models, supporting optional vision input via a projector.

## Look here to
- How to change the default GPU memory headroom (`GPU_HEADROOM_MB`) for model loading.
- Where to modify the default generation parameters like `max_new_tokens` or `temperature`.
- How to enable or disable vision support by providing an `mmproj_filename`.
- How to customize the sampling penalties applied during inference.
- How to intercept tool calls during streaming inference.
- How to force a model unload and free GPU resources.

## Not here
- The core LLM interface definition: defined in [ai/core/llms/base_llm.md](/ai/core/llms/base_llm.md).
- The mechanism for logging errors during model loading: handled via the internal `_engine_log` and checks against `ai/core/llms/load_errors.py`.
- The definition of specific chat handlers (e.g., Gemma4ChatHandler): imported from `llama_cpp`.
- The logic for parsing tool calls from text: handled by [ai/tools/tool_registry.md](/ai/tools/tool_registry.md).

## How it works
### Initializing the GGUF Engine
1. The `GGUFImageLLM.__init__` method sets up internal state, including default options (e.g., `max_new_tokens=2048`, `temperature=0.7`) and extracts penalties and stop strings from `kwargs`.
2. `_load_llm_params` is called, which first attempts to locate the GGUF file using `hf_hub_download` (checking local cache first).
3. If a vision projector (`mmproj_filename`) is present, `_load_vision_handler` is called to create a multimodal handler.
4. The `Llama` object is instantiated within `_shared_mem_lock`, and `_check_gpu_headroom` is immediately called to validate available GPU memory against `GPU_HEADROOM_MB`.
5. If loading succeeds, `_apply_template_kwargs` wraps the model's chat handler to inject template variables.

### Streaming Inference Flow
1. `chat` is called, which clears the stop event and creates a deep copy of the messages.
2. If `stream=True`, `_stream_chat` is invoked, which starts `_generate_in_thread`.
3. `_generate_in_thread` calls `self.llama_model.create_chat_completion(stream=True)`.
4. For each chunk received, the content is processed: reasoning is yielded as an italicized message, and the `handle_sentinel` logic checks for tool calls.
5. If a tool call is detected, `self.trigger("tool_detected", ...)` is called, and the stream is terminated early.
6. The thread finishes, updates token metrics via `_update_token_metrics`, and signals completion via `self.trigger(BaseModel.STREAMING_FINISHED_EVENT, full_response)`.

### Synchronous Inference Flow
1. `chat` is called with `stream=False`, which invokes `_sync_chat`.
2. `_sync_chat` calls `self.llama_model.create_chat_completion(stream=False)`.
3. The resulting text is extracted, and `ToolRegistry.parse_manual_tags(text)` is used to check for tool actions.
4. The result is either the parsed action or the raw text, and `self.trigger(BaseModel.STREAMING_FINISHED_EVENT, text)` is called.

## Changing it
### Adjusting GPU Memory Safety Margin
1. Modify the `GPU_HEADROOM_MB` class attribute in `GGUFImageLLM`.
2. If the change requires different behavior for CPU-only loads, review `_check_gpu_headroom` to see where `n_gpu_layers == 0` is checked.

### Changing Default Inference Parameters
1. Update the default values within the `self.options` dictionary initialization in `__init__` (e.g., changing `temperature: 0.7`).
2. If you want to change the default penalty keys, modify `PENALTY_KEYS`.

### Implementing a New Model Type
1. Create a new class inheriting from `BaseModel`.
2. Implement the loading logic within a method analogous to `_load_llm_params`, ensuring it handles resource acquisition and error propagation similar to how `GGUFImageLLM` uses `GpuMemoryError`.

## Contracts & pitfalls
- **GPU Memory Contract:** If `_check_gpu_headroom` raises `GpuMemoryError`, the model object is explicitly set to `None` and `gc.collect()` is called to free partial allocations before the caller retries.
- **Thread Safety:** All access to `self.llama_model` and related state during generation must be guarded by `GGUFImageLLM._shared_mem_lock`.
- **Vision Dependency:** `supports_vision` is only set to `True` if `mmproj_filename` is provided and `_load_vision_handler` successfully loads the projector.
- **Tokenization Fallback:** If `self.llama_model.tokenize` fails in `get_message_tokens`, it falls back to a rough character count approximation.
- **Shutdown:** `unload()` must be called to properly close the underlying `llama.cpp` resources and clear the CUDA cache if PyTorch is available.

## Configuration
No configuration.
