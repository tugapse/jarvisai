# RelayFallback (`ai/modules/server/relay_fallback.py`)

This file manages the logic for using a local fallback model when the primary Brain Server is unreachable or unresponsive.

## Look here to
- How to enable or disable the relay fallback mechanism globally.
- Where to configure the specific local model to use as a fallback.
- How to check if the Brain Server is currently reachable via the health probe.
- How to implement a custom model loading or health probing mechanism.
- How to track and report when a local fallback model is used during a request.

## Not here
- The definition of the Brain Server's health endpoint: check `/api/health` logic in `_default_probe`.
- The core logic for loading models: handled by `ai/services/model_orchestrator.py`.
- The persistence mechanism for settings: handled by `ai/config.py`.
- The definition of the `ProgramSetting` constants: check `ai/config.py`.

## How it works
### Initializing RelayFallback
1. An instance of `RelayFallback` is created, accepting configuration, the `relay_url`, and optional custom functions for listing configs, loading models, and probing.
2. The instance initializes internal state, including a lock (`self._lock`), and sets up thread management for idle unloading.
3. The `enabled` property checks `ProgramSetting.RELAY_FALLBACK_ENABLED` unless a fixed model is set.
4. The `model` property retrieves the configured fallback model name or the fixed model.

### Checking Server Reachability
1. The `relay_down()` method is called to determine if the Brain Server is unreachable.
2. It executes `self._probe()`, which defaults to an HTTP GET request to `/api/health` on the `relay_url`.
3. If the probe raises `httpx.ConnectError` or `httpx.ConnectTimeout`, or if the response status code is in `DOWN_STATUS` ({502, 504}), it returns a string describing the failure.
4. If the server is up or the fallback is disabled, it returns `None`.

### Loading and Using Local Model
1. When a model is needed, `local_model()` is called.
2. It checks if `self.llm` is already loaded and matches the required `self.model`. If so, it updates `self._last_used` and returns the existing model.
3. If not loaded, `self.unload()` is called to ensure no stale model is present, and then `self._load_model(key)` is executed to load the model.
4. Upon successful loading, `self._start_idle_unloader()` is initiated to manage resource cleanup.

### Idle Unloading
1. `_start_idle_unloader()` launches a daemon thread that periodically calls `unload_if_idle()`.
2. `unload_if_idle()` checks if the time since `self._last_used` exceeds the configured idle limit (derived from `ProgramSetting.SERVER_IDLE_UNLOAD_MINUTES`).
3. If the model is idle and not currently running a generation slot, `self.unload()` is called to release resources.

## Changing it
### Changing the Server Health Check Endpoint
1. Modify the `_default_probe` method in `RelayFallback` to use a different URL path or timeout configuration.
2. If a custom probe is required, pass a new callable to the `RelayFallback` constructor instead of relying on `self._default_probe`.

### Adjusting Idle Timeout Behavior
1. Modify `RelayFallback.IDLE_UNLOAD_DEFAULT_MINUTES` or change how `idle_unload_seconds()` reads `ProgramSetting.SERVER_IDLE_UNLOAD_MINUTES` in `unload_if_idle()`.
2. Ensure that the `stop()` method is called when the application shuts down to prevent orphaned threads.

## Contracts & pitfalls
- The `_notifier` ContextVar must be correctly set and reset within the scope of any request handler that uses `fallback_notices` to ensure notifications are correctly routed.
- `configure()` requires that if `new_enabled` is true, `new_model` must be set, otherwise `FallbackError` is raised.
- The `_default_list_configs` relies on `ai/services/model_orchestrator.py` and `ai/services/engine_manager.py` to correctly identify loadable models (i.e., not "jarvis").
- The `httpx` exceptions checked in `connect_failure` and `_default_probe` define what constitutes a "down" server; changes here affect when fallback is triggered.

## Configuration
ProgramSetting.RELAY_FALLBACK_ENABLED: Controls if the relay fallback is active (Default: False).
ProgramSetting.RELAY_FALLBACK_MODEL: Specifies the key of the local model to use as fallback (Default: None).
ProgramSetting.SERVER_IDLE_UNLOAD_MINUTES: Controls how long a loaded local model remains in memory after last use (Default: 10 minutes).
