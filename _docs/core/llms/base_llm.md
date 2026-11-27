## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| **BaseLLM** | [core/llms/base_llm.py](/core/llms/base_llm.py) |

This component defines the abstract foundation for all Language Model implementations within the system. Its primary responsibility is to manage the core lifecycle of an LLM interaction, including context preparation, state tracking, hardware initialization, and providing standardized interfaces for inference requests. It encapsulates common logic such as token counting, system prompt injection, and thread management for streaming responses.

It serves as a crucial service layer within the application architecture, acting as the abstract base class for concrete LLM providers. It interacts with configuration via [ai.config.ProgramConfig](/ai/config.md) and utilizes tools managed by [ai.tools.ToolRegistry](/ai/tools/tool_registry.md) when handling agentic workflows.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `TokenCountInfo` | Class | Tracks and calculates real-time token tracking metadata for inference context tracking. |
| `TokenCountInfo.get_log_string` | Method | Calculates context window usage percentages and prints a formatted log metric string. |
| `ModelParams` | Class | Encapsulates execution parameters, generation configurations, and sampler constraints for LLM requests. |
| `ModelParams.to_dict` | Method | Filters out uninitialized parameters and maps configurations to a standard dictionary format. |
| `BaseModel` | Class | Abstract base class handling state management, context building, and tool interception logic for inference models. |
| `BaseModel.handle_sentinel` | Method | Monitors and intercepts streaming chunks matching syntax blocks to extract raw agent tool calls. |
| `BaseModel.init_pytorch_cuda` | Method | Validates hardware capabilities and switches execution backend if PyTorch CUDA is present. |
| `BaseModel._prepare_input` | Method | Converts conversations into raw string formats or explicit tokens using templates or legacy text logic. |
| `BaseModel.add_event` | Method | Registers callback functions to hook into specific model execution lifecycle steps. |
| `BaseModel.trigger` | Method | Executes all registered listener callbacks tied to a specific system event string. |
| `BaseModel.create_message` | Static Method | Constructs a structured message dictionary mapping role types to text payloads. |
| `BaseModel.get_system_info` | Method | Fetches host environment specs to pass down real-time OS and time data to system prompts. |
| `BaseModel.check_system_prompt` | Method | Ensures system metadata context sits atop history arrays, altering roles to fit prompt setups. |
| `BaseModel.clean_cache` | Method | Flushes residual memory buffers and invokes garbage collection routines to free hardware VRAM. |
| `BaseModel.is_gpu_available` | Method | Checks if the internal inference state and driver setups permit hardware GPU computing. |
| `BaseModel.request_shutdown` | Method | Halts running generation streams, signals execution exit, and cleans local memory allocations. |
| `BaseModel.join_generation_thread` | Method | Blocks execution until the background streaming generation thread fully unwinds or times out. |
| `BaseModel.image_to_data_url` | Static Method | A data URL for an image given as a data URL, a file path or a PIL image. |
| `BaseModel.chat` | Method | Abstract interface endpoint intended to process conversations and deliver textual streams. |
| `BaseModel.generate_structured` | Method | Abstract interface endpoint intended to force generation streams to follow rigid structural JSON parameters. |
| `BaseModel.unload` | Method | Frees the engine's hardware allocations. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The `BaseModel` class manages the state machine for inference. Context preparation involves checking for a system prompt and applying chat templates if available, otherwise constructing a simple role-based string. Tool interception relies on monitoring specific sentinel prefixes (` (`____`, `<|`) across streamed chunks. Hardware detection uses `torch.cuda.is_available()` to set the `inference_device`.
- **Side Effects:** Interacts with the filesystem (via `BaseModel.image_to_data_url` when reading image files), spawns background threads (`_generation_thread`), and calls system-level functions via `ai.functions` (e.g., `functions.log`, `functions.get_system_info_prompt_concise`). It also manages memory via `gc.collect()` and `torch.cuda.empty_cache()`.
- **Error Handling:** Raises `NotImplementedError` for abstract methods (`chat`, `generate_structured`) if not overridden by a subclass. It handles `ImportError` when checking for PyTorch availability.

## 4. Dependencies & Configuration
**Environment & Configuration:**
- No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `os`, `gc`, `threading`, `typing`, `torch` (optional), `base64`, `io`, `mimetypes`, `PIL` (optional).
- **Internal:** [ai.config.ProgramConfig](/ai/config.md), [ai.config.ProgramSetting](/ai/config.md), [ai.functions](/ai/functions.md), [ai.entities.model_enums.InferenceBackend](/ai/entities/model_enums.md), [ai.tools.tool_registry.ToolRegistry](/ai/tools/tool_registry.md).