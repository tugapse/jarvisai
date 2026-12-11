# VectorMemoryModule (`ai/modules/vector_memory/vector_memory_module.py`)

This module wraps the `VectorMemory` system, managing its lifecycle, caching instances based on scope and session ID, and providing a controlled interface for initialization.

## Look here to
- How do I ensure only one `VectorMemory` instance is active for a specific scope and session?
- Where do I configure the path for the persistent database used by `VectorMemory`?
- How can I force a re-initialization or target a different memory collection scope?
- What happens when the cache of `VectorMemory` instances exceeds `MAX_CACHED_INSTANCES`?

## Not here
- The core logic for vector storage and retrieval is in `VectorMemory` ([ai/modules/vector_memory/vector_memory.md]).
- The definition of the LLM used for reflection is in `BaseModel` ([ai/core/llms/base_llm.md]).
- The general module registration and lifecycle management is handled by `BaseModule` ([ai/modules/base_module.md]).

## How it works
### Initializing VectorMemory
1. The `VectorMemoryModule` is instantiated with a `db_path` and optional `kwargs`.
2. `initialize(session_id, llm, scope_key)` is called.
3. A lock (`self._lock`) is acquired.
4. It checks `self._instances` for a cached instance matching `(scope_key, session_id)`.
5. If cached, the existing instance is returned (with optional LLM update).
6. If not cached, `VectorMemory` is instantiated using `session_id`, `llm`, `db_path`, `scope_key`, and `self.kwargs`.
7. The new instance is stored in `self._instances`, and the cache size is checked against `MAX_CACHED_INSTANCES`, dropping the oldest if exceeded.
8. The initialized instance is returned.

### Retrieving the Instance
1. `get_instance()` is called.
2. It returns `self._instance` if it has been initialized, otherwise `None`.

### Cleanup
1. `shutdown()` is called to clear `self._instances` and reset `self._instance` and `self._is_initialized`.

## Changing it
### Adjusting Cache Limits
1. Modify the `MAX_CACHED_INSTANCES` constant at the top of the file.
2. If the change affects memory usage patterns, review the logic within `initialize` where `self._instances.pop(next(iter(self._instances)))` is called.

### Modifying Initialization Arguments
1. Change the required arguments in `__init__` (e.g., adding a new required setting).
2. Update the `VectorMemory` instantiation call inside `initialize` to pass the new argument, ensuring it is available in `self.kwargs` or explicitly passed.

## Contracts & pitfalls
- The module relies on `session_id` and `scope_key` forming a unique tuple key for caching.
- If `initialize` fails (raises an exception), `self._instance` is set to `None` and `self._is_initialized` to `False`, preventing subsequent calls to `get_instance()` from returning a valid object until a successful re-initialization.
- The cache eviction policy is FIFO based on dictionary iteration order (`next(iter(self._instances))`).
- The `llm` passed to `initialize` only updates the LLM on a cached instance if the cached instance already has an LLM (`cached.llm is not None`).

## Configuration
No configuration.
