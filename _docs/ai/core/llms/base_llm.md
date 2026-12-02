## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| BaseModel | /ai/core/llms/base_llm.py |

This component defines the abstract base class, `BaseModel`, which serves as the foundational blueprint for all language model implementations within the system. Its primary responsibility is to manage the core lifecycle of an LLM interaction, including state tracking, context preparation, tool interception, and hardware resource management. It provides standardized interfaces (`chat`, `generate_structured`) that concrete model implementations must adhere to.

This class acts as the central service layer for LLM inference, sitting above specific backend implementations (like GGUF or PyTorch). It coordinates interactions with configuration settings via [ai/config.md], manages conversation history using structured messages, and integrates external capabilities via the [ai/tools/tool_registry.md]. It relies on utility functions found in [ai/functions.md] for system context retrieval.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `TokenCountInfo` | Class | Tracks and calculates real-time token tracking metadata for inference context tracking. |
| `TokenCountInfo.get_log_string()` | Method | Calculates context window usage percentages and returns a formatted log metric string. |
| `ModelParams` | Class | Encapsulates execution parameters, generation configurations, and sampler constraints for LLM requests. |
| `ModelParams.to_dict()` | Method | Filters out uninitialized parameters and maps configurations to a standard dictionary format. |
| `BaseModel` | Class | Abstract base class handling state management, context building, and tool interception logic for inference models. |
| `BaseModel.handle_sentinel()` | Method | Monitors and intercepts streaming chunks matching syntax blocks to extract raw agent tool calls. |
| `BaseModel.init_pytorch_cuda()` | Method | Validates hardware capabilities and switches execution backend if PyTorch CUDA is present. |
| `BaseModel._prepare_input()` | Method | Converts conversations into raw string formats or explicit tokens using templates or legacy text logic. |
| `BaseModel.add_event()` | Method | Registers callback functions to hook into specific model execution lifecycle steps. |
| `BaseModel.trigger()` | Method | Executes all registered listener callbacks tied to a specific system event string. |
| `BaseModel.create_message()` | Static Method | Constructs a structured message dictionary mapping role types to text payloads. |
| `BaseModel.get_system_info()` | Method | Fetches host environment specs to pass down real-time OS and time data to system prompts. |
| `BaseModel.check_system_prompt()` | Method | Ensures system metadata context sits atop history arrays, altering roles to fit prompt setups. |
| `BaseModel.clean_cache()` | Method | Flushes residual memory buffers and invokes garbage collection routines to free hardware VRAM. |
| `BaseModel.is_gpu_available()` | Method | Checks if the internal inference state and driver setups permit hardware GPU computing. |
| `BaseModel.request_shutdown()` | Method | Halts running generation streams, signals execution exit, and cleans local memory allocations. |
| `BaseModel.join_generation_thread()` | Method | Blocks execution until the background streaming generation thread fully unwinds or times out. |
| `BaseModel.image_to_data_url()` | Static Method | Converts an image (data URL, path, or PIL image) into a base64 data URL string. |
| `BaseModel.chat()` | Method | Abstract interface endpoint intended to process conversations and deliver textual streams. |
| `BaseModel.generate_structured()` | Method | Abstract interface endpoint intended to force generation streams to follow rigid structural JSON parameters. |
| `BaseModel.unload()` | Method | Frees the engine's hardware allocations. |

## 3. Implementation Details & Side Effects
- **Core Logic:** `BaseModel` manages the state machine for inference. It uses `TokenCountInfo` to track token usage during generation. Context preparation involves checking for `apply_chat_template` on the tokenizer; if present, it uses the template; otherwise, it constructs a simple role-based string format. Tool interception (`handle_sentinel`) uses predefined prefixes (` (`____`, `<|`) to detect and parse structured agent calls from streaming data.
- **Side Effects:** Interacts with the filesystem (via `BaseModel.image_to_data_url` when reading image files), spawns background threads (`_generation_thread`) for streaming, and interacts with hardware/OS state (checking for CUDA via `torch` import and calling `torch.cuda.empty_cache()`).
- **Error Handling:** Raises `NotImplementedError` in `chat` and `generate_structured` to enforce subclass implementation. It raises `ValueError` in `_prepare_input` if the tokenizer is not initialized.

## 4. Dependencies & Configuration
**Environment & Configuration:**
- `HIL_TOOLS` — A list of tool names configured via the application settings, used to determine which tools are available for interception.

**Module Dependencies:**
- **Standard/External:** `os`, `gc`, `threading`, `typing`, `torch`, `base64`, `io`, `mimetypes`, `PIL` (imported conditionally).
- **Internal:** [ai/config.md], [ai/functions.md], [ai/entities/model_enums.md], [ai/tools/tool_registry.md]
