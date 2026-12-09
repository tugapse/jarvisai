# BrainHub (`src/ai/modules/server/brain_hub.py`)

This file manages the core AI brain functionality, coordinating model loading, session history, and state control between the LLM orchestrator and history manager.

## Look here to
- How to change the model swapping behavior when the model is busy (ON_BUSY_WAIT, ON_BUSY_FAIL, ON_BUSY_FORCE).
- Where to find the list of all available local and remote model configurations.
- How to implement or modify the background idle model unloading mechanism.
- How to handle image generation requests using the dedicated image engine.
- How to manage the state when operating in relay mode against a remote Brain Server.

## Not here
- The specific logic for loading or unloading a single model engine: handled by [ai/services/engine_manager.py](/ai/services/engine_manager.md).
- The definition of model configuration structures: detailed in [ai/core/images/image_config.md](/ai/core/images/image_config.md) and [ai/modules/server/services/model_configs.md](/ai/modules/server/services/model_configs.md).
- The actual LLM inference execution: managed by [ai/services/model_orchestrator.py](/ai/services/model_orchestrator.md).

## How it works
### Initializing the Hub
1. The `BrainHub` is initialized with `ProgramConfig` and an optional `relay_url`.
2. If `relay_url` is present, a `RelayFallback` is instantiated for local fallback capability.
3. The `ModelOrchestrator` and `HistoryManager` are initialized.
4. The hub state is set to idle, and the idle unloader thread is started if configured.

### Loading or Swapping a Model (`get_brain`)
1. The requested `model_id` is resolved to a canonical `key` using `model_key`.
2. If the model is already loaded and matches the request, the system checks and updates the `system_prompt` if necessary.
3. If the model is not loaded, configuration data is retrieved either locally (via `EngineManager.load_config`) or remotely (via `_relay_config` if in relay mode).
4. If the model is in use (`self.busy`), `_wait_until_idle` is called, which blocks until the model is free or the `on_busy` policy is triggered (fail or force).
5. If a swap is necessary, `unload_brain` is called to free the current model.
6. `self.orchestrator.load` is called to load the new model, which raises `ModelLoadError` on failure.
7. Upon successful load, the hub state is updated, and `ProcessManager.set_state("model", key)` is called.

### Generating an Image (`generate_image`)
1. The image model `key` is determined, and configuration is fetched via `_image_config`.
2. The hub checks for pending swaps and waits if necessary, unloading the LLM if one is active.
3. The image engine is initialized or retrieved.
4. The job is built, and the engine performs `load` and `generate` operations, which run outside the main hub lock.
5. Upon completion, the job count is decremented, and the hub state is published.

### Idle Unloading (`unload_if_idle`)
1. The required idle time limit is determined via `idle_unload_seconds`, respecting `SERVER_IDLE_UNLOAD_MINUTES` from `ProgramConfig`.
2. The method checks if the hub is idle (no active generations, no agent runs, no swap pending, no knowledge building).
3. If idle and the time since `_last_activity` exceeds the limit, `unload_brain` is called to free the model.

## Changing it
### Modifying Model Busy Behavior
1. Change the constants `ON_BUSY_WAIT`, `ON_BUSY_FAIL`, or `ON_BUSY_FORCE` in `brain_hub.py`.
2. Adjust the timeout values `SWAP_WAIT_TIMEOUT` or `FORCE_STOP_TIMEOUT` if the waiting/forcing behavior needs tuning.
3. If the logic for cancelling work in `_wait_until_idle` needs modification, update the hook execution within that method.

### Changing Idle Unload Configuration
1. Modify the default value in `IDLE_UNLOAD_DEFAULT_MINUTES` in `brain_hub.py`.
2. To allow users to set this via configuration, ensure `ProgramSetting.SERVER_IDLE_UNLOAD_MINUTES` is correctly exposed in `ai/config.md`.
3. If the idle check frequency needs adjustment, modify `IDLE_CHECK_SECONDS`.

### Altering Relay Mode Behavior
1. To change the timeout for remote health checks, modify `RELAY_TIMEOUT`.
2. To change how long remote model lists are cached, modify `RELAY_CACHE_SECONDS`.
3. To change the fallback mechanism, modify the logic in `_fallback_model_configs` or the initialization of `self.fallback`.

## Contracts & pitfalls
- Model Swapping: A swap is atomic only when the hub lock is held; if `on_busy` is `wait`, the swap is queued and relies on `_idle.wait_for` to proceed.
- State Consistency: `_publish_activity` must be called after any change to `_generations`, `agent_running`, or `_image_jobs` to ensure `ProcessManager` reflects the current state.
- Image Generation Isolation: Image generation runs outside the main hub lock after model loading, meaning the hub state (`self.busy`) reflects usage during the generation, preventing swaps.
- Relay Mode: When in relay mode, the hub relies on the remote Brain Server's health and model listing; network failures result in `_relay_list_failed` being set.
- Unload Safety: `unload_brain` clears the hub state even if the underlying engine's `unload()` call fails, ensuring the hub remains in a known empty state.

## Configuration
SERVER_IDLE_UNLOAD_MINUTES: Controls how long a model stays loaded when idle. Default is 10 minutes, unless set in `config.json`.
RELAY_TIMEOUT: Timeout in seconds for network requests to the remote Brain Server. Default is 5.0.
RELAY_CACHE_SECONDS: How long the remote model list is cached before refreshing. Default is 10.0.
IDLE_CHECK_SECONDS: How often the background thread checks for idle models to unload. Default is 30.0.
