## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| OllamaModel | [core/llms/ollama_model.py](/core/llms/ollama_model.py) |

This component provides a concrete implementation of a Large Language Model interface specifically tailored to interact with a local Ollama server instance. Its primary responsibility is to manage the connection, handle model lifecycle operations (like pulling), and execute conversational exchanges with the LLM via the `ollama` library.

This class serves as a specialized service layer within the application's LLM subsystem. It inherits from [BaseModel](/ai/core/llms/base_llm.md) and utilizes utility functions from [ai.functions](/ai/functions.md) and error handling from [ai.core.llms.api_retry.wrap_error](/ai/core/llms/api_retry.md) to provide a robust, standardized interface for interacting with the Ollama provider.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `OllamaModel` | Class | Implements the LLM interface for Ollama. Initializes connection, pulls models, and handles chat interactions. |
| `OllamaModel.__init__` | Method | Initializes the model connection, sets the server IP, pulls the specified model, and configures parameters. |
| `OllamaModel.join_generation_thread` | Method | Placeholder method to clear the stop event, acknowledging that Ollama's streaming is synchronous. |
| `OllamaModel.chat` | Method | Executes the primary chat function. Supports both streaming (yielding chunks) and non-streaming responses, handling image input and generation options. |
| `OllamaModel.list` | Method | Retrieves a list of all models currently available on the connected Ollama server. |
| `OllamaModel.pull` | Method | Checks for the existence of a model locally and initiates a pull operation if it is not found. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The `chat` method routes execution based on the `stream` flag. If streaming, it calls `_stream_chat`, which iterates over the generator returned by `self.model.chat(stream=True)`, yielding content chunks and respecting an internal stop event. If not streaming, it calls `self.model.chat(stream=False)` and returns the full content. The `pull` method checks the server's model list before invoking `__pull_model`, which uses `tqdm` to display progress during the pull operation.
- **Side Effects:** Interacts heavily with the network by communicating with the Ollama server via `ollama.Client`. It also writes logs and errors using `ai.functions`.
- **Error Handling:** Catches `KeyboardInterrupt` during streaming to gracefully close the stream. In `chat`, it wraps exceptions using `wrap_error` from [ai.core.llms.api_retry.wrap_error](/ai/core/llms/api_retry.md) before raising them, ensuring the CLI reports the error while maintaining the chat session if possible.

## 4. Dependencies & Configuration
**Environment & Configuration:**
No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `typing`, `ollama`, `tqdm`
- **Internal:** [ai.core.llms.base_llm.BaseModel](/ai/core/llms/base_llm.md), [ai.core.llms.api_retry.wrap_error](/ai/core/llms/api_retry.md), [ai.functions](/ai/functions.md)