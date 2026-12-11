# HFEngine (`src/ai/core/llms/hf/hf_engine.py`)

This file implements the core logic for interacting with Hugging Face models, handling parameter extraction, synchronous generation, and asynchronous streaming inference.

## Look here to
- How to configure generation parameters like `max_new_tokens` or `temperature` for a synchronous call.
- Where to implement custom stopping logic for model generation threads.
- How to trigger the download and loading of a new Hugging Face model using `pull`.
- What to change to enable or modify the `TurboQuantCache` optimization during inference.
- How to manage the lifecycle of the background generation thread using `join_generation_thread`.

## Not here
- The definition of the base LLM interface: see [ai/core/llms/base_llm.md](/ai/core/llms/base_llm.md).
- The mechanism for logging errors: see [ai/functions.md](/ai/functions.md).
- The structure of the overall AI system events: see [ai/core/events.md](/ai/core/events.md).

## How it works
### Synchronous Response Generation
1. Call `_generate_response(input_data, options)`: Checks if `self.model` and `self.tokenizer` are loaded.
2. Calls `_extract_generation_params(options)`: Determines defaults for generation parameters (e.g., `max_new_tokens=1024`, `do_sample=True`, `temperature=0.7`) and finds the `eos_token_id`.
3. Constructs `generation_kwargs` by merging input data with extracted parameters.
4. If `self.turboquant_available` is true, injects `TurboQuantCache` into `generation_kwargs`.
5. Calls `self.model.generate(**generation_kwargs)` to get outputs.
6. Decodes the output using `self.tokenizer.decode()` and returns the full response string.

### Asynchronous Streaming Generation
1. A thread is started (implied by usage of `_generate_in_thread`).
2. Call `_generate_in_thread(...)`: Sets `stopping_criteria` using `CustomStoppingCriteria(stop_event)`.
3. Calls `model.generate(**generation_kwargs)` within the thread.
4. If successful, the streamer handles output; if an error occurs, it is caught and placed in `error_queue`.
5. In the `finally` block, `streamer.end()` is called, and `stop_event.clear()` is executed.
6. Call `join_generation_thread()`: Waits for the background thread to complete, logging a warning if the timeout is exceeded.

### Model Pulling
1. Call `pull(model_name, stream=True)`: Logs the attempt to pull the model.
2. Calls `load_pretrained(AutoTokenizer.from_pretrained, model_name)` and `load_pretrained(AutoModelForCausalLM.from_pretrained, model_name)` via [ai/core/hf_cache.md](/ai/core/hf_cache.md).
3. Returns a status message, yielding it if `stream` is True.

## Changing it
### Modifying Default Generation Parameters
1. Update the default values within `_extract_generation_params` (e.g., changing `max_new_tokens` default from 1024).
2. Ensure any downstream consumers of `_generate_response` are aware of the new defaults.

### Implementing a New Thread Stop Condition
1. Modify `CustomStoppingCriteria` to check a different condition or use a different signal mechanism instead of `self.stop_event.is_set()`.
2. Update the calling code that initializes `CustomStoppingCriteria` to provide the new signal object.

### Changing the TurboQuantCache Implementation
1. Modify the conditional block in `_generate_response` where `TurboQuantCache` is imported and injected.
2. If changing the cache parameters (e.g., `bits=4`), update the instantiation within that block.

## Contracts & pitfalls
- The `CustomStoppingCriteria` relies entirely on the external `threading.Event` being correctly set and cleared by the caller to ensure proper thread termination.
- `_generate_response` assumes that if `self.model` or `self.tokenizer` is `None`, it should return "Model not loaded."
- The synchronous generation path (`_generate_response`) truncates the response to 100 characters and escapes newlines for logging/debugging purposes.
- Errors during generation are caught and logged via `func.error` and placed in `error_queue`, which must be monitored by the caller.

## Configuration
No configuration.
