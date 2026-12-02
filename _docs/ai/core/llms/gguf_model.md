## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| GGUFImageLLM | [src/ai/core/llms/gguf_model.py](/src/ai/core/llms/gguf_model.py) |

This component provides a concrete implementation of an LLM interface using the `llama-cpp` bindings specifically for loading and running GGUF quantized models. Its primary responsibility is managing the entire lifecycle of the inference engine: downloading the model weights, initializing the `Llama` object, handling context management, and executing both synchronous and streaming inference requests.

It serves as a specialized service layer within the application architecture, inheriting from [BaseModel](/ai/core/llms/base_llm.md). It integrates model loading with external resource checks (like GPU memory via [gpu_advisor.py](/ai/services/gpu_advisor.md)) and manages complex interactions such as vision processing via projector files, while also interfacing with the [ToolRegistry](/ai/tools/tool_registry.md) to detect and execute function calls during generation.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `GGUFImageLLM` | Class | Implements the LLM interface using llama-cpp for GGUF models. Handles model loading, tokenization, and inference. |
| `GGUFImageLLM.chat` | Method | Executes the core chat functionality. Returns a token generator if `stream=True`, or the final response/tool action if `stream=False`. |
| `GGUFImageLLM.list` | Method | Returns a list describing the models supported by this instance. |
| `GGUFImageLLM.request_shutdown` | Method | Initiates a controlled shutdown sequence for the LLM engine. |
| `GGUFImageLLM.unload` | Method | Explicitly frees the loaded llama.cpp model and associated resources. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The class manages model loading via `hf_hub_download` and initializes `llama_model` using `Llama()`. Inference is handled by `_generate_in_thread` (for streaming) or `_sync_chat` (for blocking). It includes logic for checking GPU memory headroom (`_check_gpu_headroom`) before finalizing the load, and uses a sentinel mechanism (`handle_sentinel`) to detect tool calls during streaming.
- **Side Effects:** Interacts with the network (via `hf_hub_download`), reads/writes to the filesystem (for model caching), spawns threads (`_generation_thread`), and mutates external state (via `self.llama_model` and `self.stop_generation_event`).
- **Error Handling:** Catches `GpuMemoryError` during loading, raising it explicitly if GPU headroom is insufficient. It also catches general exceptions during loading, checking the internal log buffer (`_engine_log`) to distinguish between file corruption errors and GPU memory exhaustion errors.

## 4. Dependencies & Configuration
**Environment & Configuration:**
- No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `sys`, `threading`, `queue`, `gc`, `ctypes`, `collections`, `huggingface_hub`, `llama_cpp`, `torch` (optional).
- **Internal:** [ai.functions](/ai/functions.md), [ai.core.llms.base_llm.md](/ai/core/llms/base_llm.md), [ai.core.llms.load_errors.md](/ai/core/llms/load_errors.md), [ai.color.md](/ai/color.md), [ai.tools.tool_registry.md](/ai/tools/tool_registry.md), [ai.services.gpu_advisor.md](/ai/services/gpu_advisor.md).
