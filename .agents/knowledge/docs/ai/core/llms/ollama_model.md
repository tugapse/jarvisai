# OllamaModel (`ai/core/llms/ollama_model.py`)

This file implements the `OllamaModel` class, which provides an interface to interact with a local Ollama server for LLM operations like chatting and model management.

## Look here to
- How do I configure the `host` for the Ollama server connection?
- Where is the logic to check if a model exists before pulling it?
- How can I modify the generation parameters passed to `self.model.chat`?
- What is the flow when `stream=False` in the `chat` method?
- How is the progress displayed when calling `pull`?

## Not here
- The definition of `BaseModel` or `ModelParams` is in [ai/core/llms/base_llm.md](/ai/core/llms/base_llm.md).
- Error wrapping logic is handled by [ai/core/llms/api_retry.md](/ai/core/llms/api_retry.md).
- General logging and output functions are in [ai/functions.md](/ai/functions.md).

## How it works
### Initializing OllamaModel
1. `OllamaModel.__init__` is called, setting `self.server_ip` to `host` or "127.0.0.1".
2. An `ollama.Client` is instantiated using `self.server_ip`.
3. `self.pull(self.model_name)` is called to ensure the model is available.
4. `self.keep_alive` and `self.options` are set, and `_load_llm_params` is executed.

### Chatting (Streaming)
1. `chat` is called with `stream=True`.
2. `new_messages` are prepared by calling `self.check_system_prompt(messages)`.
3. If `images` are provided, they are appended to `new_messages` via `super().load_images(images)`.
4. `self.stop_generation_event` is cleared.
5. `_stream_chat` is called, which uses `self.model.chat(..., stream=True)` to iterate over chunks.
6. Each chunk's content is yielded until `self.stop_generation_event` is set or the stream ends.

### Chatting (Non-Streaming)
1. `chat` is called with `stream=False`.
2. `new_messages` are prepared as above.
3. `self.model.chat(..., stream=False)` is called.
4. If successful, the full response content is returned.
5. If an exception occurs, `wrap_error` is used, and the error is logged via `func.error` before being re-raised.

### Pulling a Model
1. `pull` checks if the model name contains ":" and appends ":latest" if not.
2. It iterates through `self.model.list().get("models")` to see if the model already exists.
3. If not found, `__pull_model` is called.
4. `__pull_model` iterates over the stream from `ollama_inst.pull(model_name, stream=True)`.
5. It uses `tqdm` to track progress based on `digest` and `total` fields in the progress object.

## Changing it
### Changing the default Ollama host
1. Modify the default value for `host` in `OllamaModel.__init__` or adjust the logic that sets `self.server_ip`.
2. Ensure any calling code that relies on the default host is updated if the default changes.

### Altering message preparation before chat
1. Modify `OllamaModel.chat` to change how `new_messages` are constructed, potentially altering the call to `self.check_system_prompt(messages)` or how `super().load_images(images)` is used.
2. If image handling logic is changed, verify that `super().load_images` in [ai/core/llms/base_llm.md](/ai/core/llms/base_llm.md) remains compatible.

## Contracts & pitfalls
- The `chat` method relies on `self.stop_generation_event` being correctly managed for interruption handling during streaming.
- If an exception occurs during non-streaming chat, the error is wrapped using `wrap_error` from [ai/core/llms/api_retry.md](/ai/core/llms/api_retry.md) and logged before being raised.
- The `pull` method assumes that if a model is not found in `self.model.list()`, it must be pulled.
- The `__pull_model` method relies on the structure of the stream returned by `ollama_inst.pull` containing `digest`, `total`, and `completed`.

## Configuration
No configuration.
