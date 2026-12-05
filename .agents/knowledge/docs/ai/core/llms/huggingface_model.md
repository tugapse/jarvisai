# HuggingFaceModel (`src/ai/core/llms/huggingface_model.py`)

This file implements the `HuggingFaceModel` class, which serves as an LLM interface by loading, managing, and running inference on models from the Hugging Face Hub, supporting quantization and streaming.

## Look here to
- How to load a model from Hugging Face Hub, including handling gated or missing repositories?
- Where to configure or check the availability of TurboQuant for KV Cache compression?
- How to modify the generation parameters (e.g., `max_new_tokens`, `temperature`) when calling `chat`?
- How to intercept tool calls detected during token streaming?
- What happens when the model fails to load during initialization?

## Not here
- The definition of the base LLM contract: see [ai/core/llms/base_llm.md](/ai/core/llms/base_llm.md).
- The specific implementation of model loading helpers: see [ai/core/llms/huggingface_model.py](/ai/core/llms/huggingface_model.py) (via mixins).
- The definition of the `ModelParams` structure: see [ai/core/llms/base_llm.md](/ai/core/llms/base_llm.md).
- The logic for tool parsing from raw text: see [ai/tools/tool_registry.md](/ai/tools/tool_registry.md).

## How it works
### Model Initialization Flow
1. The `HuggingFaceModel.__init__` method is called with `model_name` and configuration.
2. Environment variables are set globally for `bitsandbytes` and `transformers`.
3. The code checks for `turboquant` availability if `use_turboquant` is true.
4. It attempts to call `self._load_llm_params()`.
5. If `GatedRepoError`, `RepositoryNotFoundError`, or `requests.exceptions.HTTPError` occurs, a `RuntimeError` is raised immediately.
6. If any other exception occurs during loading, a critical error is logged, and the exception is raised.

### Streaming Generation Flow
1. `chat` is called with `stream=True`.
2. The `stop_generation_event` is cleared, and the `error_queue` is checked.
3. Input messages are processed via `self.check_system_prompt`.
4. Input tensors are moved to the correct device (`self.model.device` or "cuda").
5. If `self.turboquant_available`, `TurboQuantCache` is injected into `generation_kwargs`.
6. A `threading.Thread` is started to run `self._generate_in_thread` using `TextIteratorStreamer`.
7. The main thread iterates over the `streamer`, calling `self.handle_sentinel` for each token.
8. If a function call sentinel is detected, `self.trigger("tool_detected", ...)` is called, the event is set, and the function returns the action dict.
9. Upon stream completion or interruption, the thread is joined, and `BaseModel.STREAMING_FINISHED_EVENT` is triggered.

### Synchronous Generation Flow
1. `chat` is called with `stream=False`.
2. Input tensors are prepared and moved to the device.
3. `self._generate_response` is called to get the full text response.
4. `ToolRegistry.parse_manual_tags` attempts to extract a tool action from the text.
5. The resulting action or raw text is yielded.
6. If an error occurs during generation, an `LLMAPIError` is raised.

## Changing it
### Modifying Quantization Behavior
1. Change the default value of `quantization_bits` in `__init__`.
2. Update the logic within `__init__` to check for new quantization methods if needed.
3. Ensure the `generation_kwargs` construction in `chat` correctly incorporates the new method if `self.quantization_method` is changed.

### Changing the Streaming Timeout/Join Behavior
1. Modify the `timeout` value in `self._generation_thread.join(timeout=5.0)` within the `try...finally` block of `chat`.
2. Adjust the logic inside the `finally` block if different cleanup actions are required after thread termination.

## Contracts & pitfalls
- Model loading failures (GatedRepoError, etc.) must raise a `RuntimeError` to signal failure upstream, not `SystemExit`.
- The `chat` method relies on `self.stop_generation_event` being correctly managed to allow external interruption.
- When streaming, the function relies on `self.handle_sentinel` correctly identifying function call structures to trigger tool detection.
- The synchronous path relies on `ToolRegistry.parse_manual_tags` successfully parsing the response text.

## Configuration
No configuration.
