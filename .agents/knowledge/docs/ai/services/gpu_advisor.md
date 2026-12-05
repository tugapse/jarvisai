# GpuAdvisor (`src/ai/services/gpu_advisor.py`)

This file manages the resolution of `GpuMemoryError` by inspecting GPU usage and offering strategies to load a model, such as using a remote server or loading it partially on the GPU.

## Look here to
- How do I check which processes are currently using GPU memory?
- What are the options presented when a model fails to load due to `GpuMemoryError`?
- How can I force the system to use a running JARVIS server instead of loading locally?
- Where is the logic to estimate the maximum number of GPU layers that can fit?
- How is the decision made when running without an interactive terminal?

## Not here
- The definition of `GpuMemoryError` itself: found in [ai/core/llms/load_errors.md](/ai/core/llms/load_errors.md).
- The specific implementation of model loading: handled by the `loader` callable, often pointing to [ai/services/engine_manager.py](/ai/services/engine_manager.md).
- The process registry listing: provided by [ai/services/process_manager.py](/ai/services/process_manager.md).

## How it works
### Initializing GpuAdvisor
1. `GpuAdvisor.__init__` sets up the advisor using provided or default callables for GPU snapshotting (`nvidia_snapshot`), instance listing (`_registry_instances`), and configuration lookup (`_find_config`).
2. The `resolve` method is the entry point, first calling `self.snapshot()` to get the current GPU state.
3. It then calls `self._describe()` to output a summary of GPU holders and available servers.
4. `self._choices()` generates a list of possible actions based on the snapshot and servers.
5. If `self.interactive` is False, it automatically selects a choice (prioritizing an existing matching server, otherwise defaulting to partial load) and calls `self._run()`.
6. If interactive, it prompts the user via `self.ask()` to select an option, and then calls `self._run()` with the selected choice.

### Loading Partially on GPU
1. `load_partial` calls `_upper_bound` to determine the maximum possible GPU layers based on free memory.
2. `_upper_bound` calculates a theoretical maximum layer count, constrained by the model's layer count and available free memory.
3. `_partial` performs a binary search between 0 and the calculated `top` layers, calling `_try_layers` for each midpoint.
4. `_try_layers` attempts to load the model with the specified layers using `self.loader`. If it fails with `GpuMemoryError`, it records the failure and returns `None`.
5. The binary search refines the best fit, eventually returning the best-fitting loaded model or raising the initial error if even CPU-only fails.

### Using a Remote Server
1. `_choices` iterates through available servers found via `self.instances()`.
2. If a server matches the model key via `self._same_model`, a "Use the running server: it already has this model" choice is created.
3. For all servers, choices are created to either use the server as-is or ask it to switch to the current model, potentially with `on_busy` set to "wait" or "force".
4. `_via_server` constructs a client configuration using `ai.services.local_server.client_config` and loads the model via `self.loader`.

## Changing it
### Changing the default GPU snapshot mechanism
1. Modify the `snapshot` argument in `GpuAdvisor.__init__` to pass a custom callable.
2. Ensure the custom callable returns a `GpuSnapshot` or `None` to match the expected interface.
3. If the custom snapshot relies on external state, ensure that state is managed correctly across calls to `resolve`.

### Adjusting the partial load memory calculation
1. Modify the `PARTIAL_HEADROOM` class attribute in `GpuAdvisor`.
2. Update the logic within `_upper_bound` if the relationship between free memory and layer capacity needs refinement beyond the current calculation.

## Contracts & pitfalls
- The `_try_layers` method relies on `self.loader` raising `GpuMemoryError` specifically when a load fails due to insufficient VRAM for the specified layers.
- The binary search in `_partial` requires that if a load succeeds for `N` layers, it must also succeed for any number of layers less than `N`.
- `_unload` must be called correctly after a successful partial load attempt if a larger attempt is needed, to free memory before the next test.
- The `_registry_instances` relies on `ai.services.directory_manager.DirectoryManager` and `ai.services.process_manager.ProcessManager` to correctly list running JARVIS instances.
- `_same_model` relies on `ai.services.local_server.same_model` to correctly compare model keys and configurations.

## Configuration
No configuration.
