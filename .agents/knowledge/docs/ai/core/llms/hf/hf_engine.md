# HFEngine (`src/ai/core/llms/hf/hf_engine.py`)

This file implements the core logic for interacting with Hugging Face models, handling parameter extraction, synchronous generation, and asynchronous streaming inference.

## Look here to
- how to configure custom stopping criteria for model generation
- what parameters are used when calling `model.generate()` synchronously
- how to trigger a model download and load using `pull`
- how to ensure the background generation thread terminates correctly
- where the default values for `max_new_tokens`, `top_k`, and `temperature` are set

## Not here
- The definition of the base LLM interface: see [ai/core/llms/base_llm.md](/ai/core/llms/base_llm.md).
- The specific implementation of caching: see [ai/core/hf_cache.md](/ai/core/hf_cache.md).
- The definition of general logging utilities: see [ai/functions.md](/ai/functions.md).

## How it works
### Synchronous Generation Flow
1. `_generate_response` is called with `input_data` and optional `options`.
2. `_extract_generation_params` merges `self.options` with `options` to determine `max_new_tokens`, `do_sample`, `top_k`, `top_p`, `temperature`, and `eos_token_id`.
3. `generation_kwargs` are constructed using these parameters, including `pad_token_id` and `eos_token_id`.
4. If `self.turboquant_available` is true, `TurboQuantCache` is injected into `generation_kwargs`.
5. `self.model.generate(**generation_kwargs)` is called to get synchronous outputs.
6. The output tensor is decoded using `self.tokenizer.decode()`, and the response is returned.

### Asynchronous Streaming Flow
1. The process is initiated by calling `_generate_in_thread`.
2. `_generate_in_thread` sets up `generation_kwargs` by adding `CustomStoppingCriteria(stop_event)` to `stopping_criteria`.
3. `model.generate(**generation_kwargs)` is called within a separate thread.
4. The generation runs until the `stop_event` is set or generation completes.
5. Upon completion or error, the `finally` block executes, calling `streamer.end()` and clearing `stop_event`.
6. `join_generation_thread` is called externally to wait for the thread to finish.

### Model Pulling Flow
1. `pull(model_name, stream)` is called.
2. `load_pretrained` is called twice: once for `AutoTokenizer.from_pretrained` and once for `AutoModelForCausalLM.from_pretrained` using `model_name`.
3. If `stream` is True, a status message is yielded; otherwise, the message is returned.

## Changing it
### Modifying Default Generation Parameters
1. Update the default values (e.g., `1024` for `max_new_tokens`) within `_extract_generation_params` in `src/ai/core/llms/hf/hf_engine.py`.
2. If the change affects how parameters are exposed, update the documentation in `src/ai/core/llms/hf/hf_engine.md`.

### Integrating a New Quantization Method
1. Introduce the new quantization logic within `_generate_response` in `src/ai/core/llms/hf/hf_engine.py`.
2. Update the conditional check (`if self.turboquant_available:`) to include the new method's availability check.
3. Ensure the necessary imports for the new quantization library are present.

## Contracts & pitfalls
- The synchronous generation relies on `self.tokenizer.eos_token_id` being correctly set; if it is `None` and `pad_token_id` is also missing, generation may not terminate cleanly (logs a warning).
- The asynchronous thread must be joined via `join_generation_thread` to ensure cleanup and resource release.
- Errors during generation are caught as `RuntimeError` (CUDA/Runtime) or general `Exception`, and the error message is placed into `error_queue`.
- The `CustomStoppingCriteria` relies on an external `threading.Event` being correctly managed by the caller to signal termination.

## Configuration
No configuration.
