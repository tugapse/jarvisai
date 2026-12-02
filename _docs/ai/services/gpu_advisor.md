## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| GpuAdvisor | [/ai/services/gpu_advisor.py](/ai/services/gpu_advisor.py) |

This component is designed to resolve `GpuMemoryError` exceptions that occur when a local language model fails to load due to insufficient GPU memory. Its primary responsibility is to diagnose the memory bottleneck by identifying which processes are currently utilizing GPU resources, and then presenting the user with actionable strategies to proceed.

GpuAdvisor functions as a critical decision-making service within the application architecture. When a memory failure occurs, it consults system state information—obtained via `nvidia-smi` or other provided snapshots—and checks the status of running JARVIS instances via [ai/services/process_manager.py](/ai/services/process_manager.py). It then offers choices ranging from using an existing remote server instance to loading the model partially onto the GPU, fitting into the overall model loading and execution pipeline.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| GpuHolder | Class | Represents a process actively using GPU memory, tracking PID, name, and usage. |
| GpuSnapshot | Class | Aggregates the current state of GPU memory, including free/total memory and a list of `GpuHolder`s. |
| Choice | Class | A wrapper for a user selection, containing a label and a callable function (`run`) to execute the chosen action. |
| nvidia_snapshot | Function | Queries the system (via `nvidia-smi`) to return an optional `GpuSnapshot` detailing GPU memory usage and holders. |
| GpuAdvisor | Class | Manages the entire memory resolution process, providing methods to diagnose and resolve `GpuMemoryError`. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The `GpuAdvisor` uses `nvidia_snapshot` to gather system state. It then calculates an upper bound for GPU layers that can fit (`_upper_bound`) based on available memory and model size. It employs a binary search (`_partial`) to find the maximum number of layers that can be loaded successfully, falling back to CPU-only loading if necessary. The `resolve` method orchestrates the display of system status (`_describe`) and presents user options (`_choices`).
- **Side Effects:** The component interacts heavily with the operating system by executing external commands (`subprocess.run` calling `nvidia-smi`) to gather system metrics. It also interacts with the filesystem via `os.path.getsize` and relies on external services (like those managed by [ai/services/process_manager.py](/ai/services/process_manager.py)) to query running instances.
- **Error Handling:** It catches `OSError`, `ValueError`, and `IndexError` during system snapshot retrieval. During model loading, it catches `GpuMemoryError` to trigger the partial loading logic. The `_run` method ensures that if even CPU-only loading fails, the original `GpuMemoryError` is re-raised with a message.

## 4. Dependencies & Configuration
**Environment & Configuration:**
- No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `copy`, `gc`, `os`, `subprocess`, `sys`, `dataclasses`, `typing`.
- **Internal:** [ai/functions.md](/ai/functions.md), [ai/color.md](/ai/color.md), [ai/core/llms/load_errors.md](/ai/core/llms/load_errors.md), [ai/services/local_server.md](/ai/services/local_server.md), [ai/services/process_manager.md](/ai/services/process_manager.md), [ai/services/directory_manager.md](/ai/services/directory_manager.md), [ai/services/engine_manager.md](/ai/services/engine_manager.md), [ai/services/model_orchestrator.md](/ai/services/model_orchestrator.md).
