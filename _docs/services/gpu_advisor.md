## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| GpuAdvisor | [services/gpu_advisor.py](/services/gpu_advisor.py) |

This component addresses the critical issue where a local language model fails to load due to insufficient free GPU memory, indicated by a `GpuMemoryError`. Its primary responsibility is to diagnose the memory shortage by identifying which processes are consuming GPU resources and to offer actionable solutions to the user or system.

GpuAdvisor functions as a specialized service layer within the application architecture. It interfaces with system tools like `nvidia-smi` via the `nvidia_snapshot` function to gather hardware state, and it interacts with the [ProcessManager](/ai/services/process_manager.md) to list running JARVIS instances. It ultimately decides whether to load the model partially, route the request to a running server instance, or inform the user of the constraints.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `GpuHolder` | Class | Represents a single process utilizing GPU memory, tracking its PID, name, and usage. |
| `GpuSnapshot` | Class | Aggregates the state of the GPU, including total memory, free memory, and a list of `GpuHolder` instances. |
| `Choice` | Class | A container for a user-selectable action, holding a label and a callable function to execute the choice. |
| `model_key` | Function | Generates a canonical, standardized string key for a model configuration based on its name or path. |
| `nvidia_snapshot` | Function | Executes `nvidia-smi` to retrieve the current free and total GPU memory, along with a list of memory-consuming processes. Returns `None` if the command fails. |
| `GpuAdvisor` | Class | The main orchestrator that resolves `GpuMemoryError` by analyzing GPU usage and presenting resolution choices. |
| `GpuAdvisor.load_partial` | Method | Attempts to load the model by determining the maximum number of layers that fit into the available free GPU memory, without prompting the user. |
| `GpuAdvisor.resolve` | Method | The primary entry point. It describes the current GPU state, presents user choices (if interactive), and executes the chosen action to return a working model instance. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The core logic revolves around three phases: discovery (using `nvidia_snapshot` and `_registry_instances` to map usage), decision-making (comparing required memory against available memory and server capabilities), and execution. The `_partial` method uses a binary search approach over the number of GPU layers to find the optimal balance between GPU acceleration and memory constraints.
- **Side Effects:** The code extensively interacts with the operating system by spawning external processes via `subprocess.run` (specifically calling `nvidia-smi`). It reads and writes to the filesystem indirectly when loading models via `EngineManager.load_config` (called within `_find_config`). It also mutates external state by attempting to load or unload LLM instances via the `loader`.
- **Error Handling:** It catches `OSError`, `ValueError`, `IndexError`, and `subprocess.SubprocessError` within `nvidia_snapshot` to gracefully return `None` if system commands fail. The `resolve` method handles `GpuMemoryError` by either executing a fallback policy or by presenting options to the user, ensuring that even if the best option fails, the user is informed.

## 4. Dependencies & Configuration
**Environment & Configuration:**
No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `copy`, `gc`, `os`, `subprocess`, `sys`, `dataclasses`, `typing`.
- **Internal:** [ai.functions](/ai/functions.md), [ai.color](/ai/color.md), [ai.core.llms.load_errors.GpuMemoryError](/ai/core/llms/load_errors.md), [ai.services.process_manager.ProcessManager](/ai/services/process_manager.md), [ai.services.engine_manager.EngineManager](/ai/services/engine_manager.md), [ai.services.model_orchestrator.ModelOrchestrator](/ai/services/model_orchestrator.md).