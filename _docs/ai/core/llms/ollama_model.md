## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| OllamaModel | /ai/core/llms/ollama_model.py |

This component provides a concrete implementation of a Large Language Model interface specifically tailored to interact with a local Ollama server instance. Its primary responsibility is to manage the connection, handle model lifecycle operations (like pulling), and facilitate conversational interaction (chatting) with the specified local model.

This class serves as a specialized service layer within the application's LLM infrastructure. It inherits from [BaseModel](/ai/core/llms/base_llm.md), allowing it to conform to the application's standard LLM interface. It utilizes utilities from [api_retry](/ai/core/llms/api_retry.md) for robust communication and relies on [ai/functions.md] for logging and output operations.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `OllamaModel` | Class | Implements an LLM bot using the Ollama library, handling initialization and interaction with a local Ollama server. |
| `join_generation_thread` | Method | Placeholder method to clear the stop event, as Ollama's streaming is synchronous. |
| `chat` | Method | Allows the bot to chat with users, yielding chunks if streaming is enabled or returning the full response otherwise. |
| `list` | Method | Retrieves a list of all available models currently hosted on the Ollama server. |
| `pull` | Method | Checks if a model exists locally and initiates the download (pull) if it is not found. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The `chat` method manages the interaction flow, first checking for system prompts and image inputs before calling the underlying Ollama client. If streaming is requested, it iterates over the response chunks, yielding content until an interruption or completion. The `pull` method queries the server for existing models and calls the private `__pull_model` method if the requested model is missing.
- **Side Effects:** Interacts with the network (connecting to the Ollama server), reads/writes to external state (model availability on the server), and uses `tqdm` for progress visualization during model pulling.
- **Error Handling:** Catches `KeyboardInterrupt` during streaming to gracefully stop the generation process. Critical communication errors are caught, wrapped using `wrap_error` from [ai/core/llms/api_retry.md], and then re-raised.

## 4. Dependencies & Configuration
**Environment & Configuration:**
- No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `ollama`, `tqdm`, `typing`
- **Internal:** [ai/core/llms/base_llm.md], [ai/core/llms/api_retry.md], [ai/functions.md]
