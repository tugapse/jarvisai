# HuggingFaceModel (`src/ai/core/llms/huggingface_model.py`)

This file implements the `HuggingFaceModel` class, which integrates Hugging Face models for LLM functionality, managing loading, quantization (AWQ & BNB), and streaming responses.

## Look here to
- How to load a model from Hugging Face Hub, including handling gated or missing repositories?
- Where to configure or check the availability of TurboQuant for KV Cache compression?
- How to modify the generation parameters (e.g., temperature, max_new_tokens) for streaming vs. synchronous calls?
- What are the specific error conditions that cause `HuggingFaceModel` initialization to fail?
- How to intercept tool calls detected during token streaming?

## Not here
- The definition of the base LLM contract: see [ai/core/llms/base_llm.md](/ai/core/llms/base_llm.md).
- The mechanism for handling API retries: see [ai/core/llms/api_retry.md](/ai/core/llms/api_retry.md).
- The definition of system prompts and message structures: see [ai/core/events.md](/ai/core/events.md).
- The logic for parsing manual tool tags from synchronous output: see [ai/tools/tool_registry.md](/ai/tools/tool_registry.md).

## How it works
### Initialization Flow
1. `HuggingFaceModel.__init__` is called, setting up internal state, including checking for `turboquant` availability.
2. `self._load_llm_params()` is called within a `try...except` block to load model parameters.
3. If `GatedRepoError` or `RepositoryNotFoundError` occurs, a `RuntimeError` is raised immediately, setting `self.model` and `self.tokenizer` to `None`.
4. If any other exception occurs during loading, a critical error is logged, and `self.model`/`self.tokenizer` are set to `None`.

### Streaming Generation Flow
1. `HuggingFaceModel.chat` is called with `stream=True`.
2. Input messages are processed via `self.check_system_prompt()`.
3. Input data is prepared via `self._prepare_input()` and moved to the appropriate device (GPU/CPU).
4. If `self.turboquant_available` is true, `TurboQuantCache` is injected into `generation_kwargs`.
5. A `threading.Thread` is started to execute `self._generate_in_thread` using `TextIteratorStreamer`.
6. The main thread iterates over the `streamer`, calling `self.handle_sentinel()` on each token.
7. If a function call sentinel is detected, `self.trigger("tool_detected", ...)` is called, the event is yielded, and the stream returns.
8. Upon stream completion or interruption, the thread is joined, and `BaseModel.STREAMING_FINISHED_EVENT` is triggered.

### Synchronous Generation Flow
1. `HuggingFaceModel.chat` is called with `stream=False`.
2. Input data is prepared and moved to the device.
3. `self._generate_response()` is called to get the full response text.
4. `ToolRegistry.parse_manual_tags()` is used to check for tool actions in the text.
5. The resulting action or text is yielded.

## Changing it
### Modifying Quantization Behavior
1. Change the default `quantization_method` in `__init__` if you wish to default away from "bitsandbytes".
2. Adjust the logic within `__init__` to change the default value of `self.quantization_bits`.
3. If changing the default quantization method requires different loading logic, update the `try...except` block surrounding `self._load_llm_params()`.

### Altering Streaming Interception Logic
1. Modify `self.handle_sentinel()` to change how sentinel tokens are processed.
2. If you need to change the event triggered upon tool detection, update the call to `self.trigger("tool_detected", out["name"])`.
3. Adjust the logic in the `try...except` block within the streaming path to change when `self.stop_generation_event.set()` is called.

## Contracts & pitfalls
- Model loading failures (e.g., `GatedRepoError`, `RepositoryNotFoundError`) result in a `RuntimeError` being raised during `__init__`, which must be handled by the caller (ModelOrchestrator).
- The `chat` method relies on `self.stop_generation_event` being correctly managed to ensure thread cleanup (`self._generation_thread.join(timeout=5.0)`).
- If streaming is active, the `self.error_queue` must be checked before starting generation to ensure no prior errors are present.
- The synchronous path relies on `ToolRegistry.parse_manual_tags` successfully extracting actions; if this fails, the raw text is returned.

## Configuration
No configuration.
