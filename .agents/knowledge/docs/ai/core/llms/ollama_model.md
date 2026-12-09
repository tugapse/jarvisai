# OllamaModel (`src/ai/core/llms/ollama_model.py`)

This file implements the `OllamaModel` class, which acts as an interface to interact with a local Ollama server for LLM operations, including chat, model pulling, and listing available models.

## Look here to
- How do I configure the `host` IP address for the Ollama server?
- Where is the logic for streaming responses when calling `chat`?
- How can I force the model to pull a specific version (e.g., `llama2:7b`)?
- What happens when an error occurs during a chat request?
- How is the model pull progress displayed?

## Not here
- The definition of `BaseModel` or `ModelParams` is in [ai/core/llms/base_llm.md](/ai/core/llms/base_llm.md).
- The implementation of error wrapping is in [ai/core/llms/api_retry.md](/ai/core/llms/api_retry.md).
- General utility logging functions are in [ai/functions.md](/ai/functions.md).

## How it works
### Initializing OllamaModel
1. `OllamaModel.__init__` is called, setting `self.server_ip` to `host` or "127.0.0.1".
2. An `ollama.Client` is instantiated using `self.server_ip`.
3. `self.pull(self.model_name)` is called immediately to ensure the model is available.
4. `self.options` are set from `model_params` or default `ModelParams()`.
5. `self._load_llm_params(**kargs)` is called to finalize initialization parameters.

### Chatting (Streaming)
1. `chat` is called with `stream=True`.
2. `self.stop_generation_event` is cleared.
3. `_stream_chat` is called, which uses `self.model.chat(..., stream=True)`.
4. `_stream_chat` iterates over the response chunks, yielding `chunks['message']['content']` for each chunk.
5. It checks `self.stop_generation_event` within the loop; if set, it closes the response and breaks.

### Chatting (Non-Streaming)
1. `chat` is called with `stream=False`.
2. `self.model.chat(..., stream=False)` is called, which returns the full response dictionary.
3. The content is extracted from `response['message']['content']` and returned.
4. If an exception occurs, `wrap_error` is used, logged via `func.error`, and the wrapped error is raised.

### Pulling a Model
1. `pull` checks if the model name contains ":" (if not, appends ":latest").
2. It calls `self.model.list()` to check for existing models.
3. If the model is not found in the list, `self.__pull_model` is called.
4. `__pull_model` iterates over the stream from `ollama_inst.pull(model_name, stream=True)`.
5. It uses `tqdm` to track progress based on `digest` and `total` fields in the progress object.

## Changing it
### Changing the default Ollama host
1. Modify the default value for `host` in `OllamaModel.__init__` if you want to change the default from "127.0.0.1".
2. Ensure any calling code that relies on the default behavior is updated if the default changes.

### Modifying chat options or behavior
1. Adjust the logic within `chat` to modify how `gen_options` are merged or how `new_messages` are constructed before calling `self.model.chat`.
2. If changing the streaming behavior, ensure `_stream_chat` correctly handles the `stop_generation_event` logic.

## Contracts & pitfalls
- The `chat` method relies on `self.stop_generation_event` being correctly managed by the caller to allow for graceful interruption.
- `chat` assumes that if `stream=False`, the response structure will contain `['message']['content']`.
- `__pull_model` relies on the structure of the stream returned by `ollama_inst.pull`, specifically expecting `digest`, `total`, and `completed` fields for progress tracking.
- The `chat` method handles exceptions by wrapping them using `wrap_error` from [ai/core/llms/api_retry.md](/ai/core/llms/api_retry.md) and logging them via `func.error`.

## Configuration
No configuration.
