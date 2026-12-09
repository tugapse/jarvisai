# GpuAdvisor (`src/ai/services/gpu_advisor.py`)

This file manages GPU memory exhaustion by diagnosing which processes are using GPU resources and offering strategies to load a model, such as offloading layers or using a remote server.

## Look here to
- How do I check the current state of NVIDIA or AMD GPU memory usage?
- Where is the logic to determine the maximum number of GPU layers that can fit?
- How can I force the system to use a remote JARVIS server instead of loading locally?
- What are the options presented to the user when a `GpuMemoryError` occurs?
- How is the system configured to decide between local loading and server usage when non-interactive?

## Not here
- The specific implementation of model loading: handled by the loader passed to `GpuAdvisor` (defaulting to `ai/services/engine_manager.py`).
- The definition of GPU memory errors: found in `ai/core/llms/load_errors.py`.
- The process registry listing: managed by `ai/services/process_manager.py`.

## How it works
### Initializing GpuAdvisor
1. `GpuAdvisor.__init__` is called, setting up dependencies like `loader` (defaulting to `ai/services/engine_manager.py.EngineManager.load_model_instance`), `snapshot` (defaulting to `gpu_snapshot`), and `instances` (defaulting to `_registry_instances`).
2. `_registry_instances` calls `ai/services/directory_manager.py.DirectoryManager` to get the PID directory and then uses `ai/services/process_manager.py.ProcessManager.list_instances` to populate the list of running JARVIS instances.

### Determining GPU State
1. `gpu_snapshot` calls `nvidia_snapshot` (for NVIDIA) or `amd_snapshot` (for AMD, Windows only) to get a `GpuSnapshot`.
2. `nvidia_snapshot` executes `nvidia-smi` to query free/total memory and processes using the first NVIDIA GPU.
3. `amd_snapshot` (if on Windows) calls `ai/services/amd_gpu.py.amd_gpu.adapters()` to find the largest AMD GPU and then uses `ai/services/amd_gpu.py.amd_gpu.processes()` to list holders.

### Resolving Memory Error
1. `resolve` is called with a `GpuMemoryError`.
2. `_describe` is called to print a summary of GPU usage, listing processes and available servers.
3. `_choices` generates a list of `Choice` objects: options to use a server, or to attempt partial loading via `_partial`.
4. If `interactive` is False, `resolve` automatically selects a choice based on `auto_server` and executes it via `_run`.
5. If `interactive` is True, the user is prompted via `self.ask` to select an option, which is then executed via `_run`.
6. `_partial` calculates the upper bound using `_upper_bound` (which reads model metadata via `llama_cpp` if available) and then performs a binary search using `_try_layers` to find the maximum number of layers that fit, finally returning the best loaded model.

## Changing it
### Adjusting GPU Snapshot Sources
1. Modify `gpu_snapshot` to prioritize a different GPU type or add logic for other hardware.
2. Update `nvidia_snapshot` if the `nvidia-smi` command arguments or expected output format change.
3. Update `amd_snapshot` if the logic for selecting the "biggest AMD GPU" needs refinement.

### Changing Partial Load Strategy
1. Modify `GpuAdvisor.PARTIAL_HEADROOM` to change the memory allocation strategy for layers.
2. Adjust `_upper_bound` to change how layer count is estimated from model metadata or free memory.
3. Modify `_try_layers` to change the configuration passed to the `loader` when setting `n_gpu_layers`.

## Contracts & pitfalls
- The `GpuAdvisor` relies on external system commands (`nvidia-smi`) succeeding; failure results in `None` snapshots.
- `_block_count` relies on `llama_cpp` being available and the GGUF metadata structure being present.
- The binary search in `_partial` assumes that if a load fails for `N` layers, it will also fail for `N+1` layers.
- `_unload` attempts to call an `unload` method on the loaded LLM; if this fails, it logs a debug message but continues.
- The `_same_model` check relies on `ai/services/local_server.py.same_model` correctly comparing model keys.

## Configuration
No configuration.
