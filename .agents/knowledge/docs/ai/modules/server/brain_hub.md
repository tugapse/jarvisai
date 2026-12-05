# BrainHub (`ai/modules/server/brain_hub.py`)

Central orchestrator for managing loaded LLM instances, concurrency locks, session history JSON files, idle model unloading, and remote relay forwarding.

## Look here to
- change model swap handling when the engine is busy (`wait`, `fail`, `force` policies)
- adjust background idle model unloading behavior or check interval
- modify chat history session loading, updates, and persistence
- manage model leases (`ModelLease`) for chat generation or web agent runs
- configure remote relay mode to delegate inference to another Brain Server

## Not here
- low-level engine loading logic or GGUF/Gemini specifics: handled by [ModelOrchestrator](/ai/services/model_orchestrator.md) and [EngineManager](/ai/services/engine_manager.md).
- session persistent file lookup logic: handled by [HistoryManager](/ai/services/history_manager.md).
- process-wide telemetry state storage: defined in [ProcessManager](/ai/services/process_manager.md).

## How it works

### Loading or swapping models
1. `get_brain` normalizes `model_id` via `model_key`.
2. If the requested model is already loaded, it updates `system_prompt` on the active instance and returns it.
3. If a different model is active and `busy` is `True` (`_generations > 0` or `_agent_running`), `_wait_until_idle` enforces `on_busy`:
   - `ON_BUSY_WAIT`: waits on condition `_idle` for up to `SWAP_WAIT_TIMEOUT` (300s).
   - `ON_BUSY_FAIL`: raises [ModelBusyError](/ai/modules/server/exceptions.md).
   - `ON_BUSY_FORCE`: triggers registered `_cancel_hooks` and signals `stop_generation_event`.
4. `unload_brain` frees existing GPU/CPU resources via [ModelOrchestrator](/ai/services/model_orchestrator.md).
5. If `relay_url` is set, `_relay_config` constructs a `jarvis` remote client config; otherwise, local config is loaded from disk.
6. [ModelOrchestrator](/ai/services/model_orchestrator.md) loads the model with `intercept_tools = False`, updates state in [ProcessManager](/ai/services/process_manager.md), and marks the model hot.

### Acquiring a generation lease
1. `acquire` calls `get_brain` under `_lock`, increments `_generations`, and returns a `ModelLease`.
2. `ModelLease` acts as a context manager; calling `release` or exiting decrements `_generations`, notifies `_idle`, and updates activity state.
3. `stop_generation_for` checks if a lease is the sole user of the model and triggers the underlying engine's `stop_generation_event`.

### History state management
1. `route_memory` updates `history_file` and loads session JSON via `load_history_from_json`.
2. `add_history_message` appends structured user/assistant messages with ISO timestamps and flushes memory to disk with `save_history_to_json`.

### Automatic idle model unloading
1. `start_idle_unloader` launches background thread `brain-idle-unload` checking every 30 seconds (`IDLE_CHECK_SECONDS`).
2. `unload_if_idle` checks if elapsed time since `_last_activity` exceeds `idle_unload_seconds` (reads `SERVER_IDLE_UNLOAD_MINUTES`).
3. If idle and not `busy`, `unload_target`, or building knowledge, it invokes `unload_brain`.

## Changing it

### Adding a new busy swap policy
1. Add policy string constant to `ON_BUSY_POLICIES`.
2. Update `_wait_until_idle` with logic for the new strategy.
3. Update callers in server API endpoints passing `on_busy`.

### Modifying model config discovery
1. Edit `list_model_configs` to extract new model settings or properties from `EngineManager.load_config` ([EngineManager](/ai/services/engine_manager.md)).
2. Update `_remote_model_configs` and `_relay_config` if the property needs relay support across server nodes.

## Contracts & pitfalls
- Thread safety: model loads, unloads, and activity state changes rely on reentrant lock `_lock` and condition variable `_idle`.
- Empty state on failed load: if model loading fails during a swap, `current_model_id` and `orchestrator.llm` are reset to `None` to prevent corrupted engine states.
- Local vs Relay loadability: `is_loadable` prevents loading `jarvis` configs locally on a server instance to avoid infinite self-referential relay loops.
- Idle unload suppression: idle unloading is disabled (`idle_unload_seconds` returns `0.0`) when operating in `relay_url` mode.

## Configuration
- `SERVER_IDLE_UNLOAD_MINUTES`: minutes of inactivity before unloading model from memory (default `10`). Read via [ProgramConfig](/ai/config.md).
