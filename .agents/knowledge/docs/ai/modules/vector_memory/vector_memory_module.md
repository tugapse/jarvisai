# VectorMemoryModule (`src/ai/modules/vector_memory/vector_memory_module.py`)

This file wraps the `VectorMemory` system, providing a managed interface for initialization, session context handling, and lifecycle control within the module registry.

## Look here to
- How do I ensure the `VectorMemory` instance is correctly re-targeted for a new session without recreating it?
- Where do I configure the path for the persistent database used by `VectorMemory`?
- How is the `VectorMemoryModule` initialized before the session context (like `llm`) is available?
- What happens if the underlying `VectorMemory` instantiation fails during `initialize()`?

## Not here
- The core logic for vector storage and retrieval is in [ai/modules/vector_memory/vector_memory.md](/ai/modules/vector_memory/vector_memory.md).
- The definition of the LLM interface used for reflection is in [ai/core/llms/base_llm.md](/ai/core/llms/base_llm.md).
- The module registration mechanism is handled by [ai/modules/base_module.py](/ai/modules/base_module.md).

## How it works
### Initializing VectorMemoryModule
1. An instance of `VectorMemoryModule` is created, storing `db_path` and `kwargs`.
2. The `initialize` method is called, receiving `session_id`, `llm`, and optional `scope_key`.
3. The `scope_key` defaults to `session_id` if not provided.
4. A lock (`self._lock`) is acquired to ensure thread safety.
5. The code checks if an existing instance (`self._instance`) matches the current `scope_key`. If so, it updates `session_id` and potentially the `llm` reference and returns early.
6. If no match, it attempts to create a new `VectorMemory` instance using `VectorMemory(session_id=session_id, llm=llm, db_path=self.db_path, scope_key=scope_key, **self.kwargs)`.
7. If creation succeeds, `self._instance` is set and `self._is_initialized` becomes True.
8. If creation raises an `Exception`, `func.error` is called, and the instance remains unset (`self._instance = None`, `self._is_initialized = False`).

### Retrieving the instance
1. `get_instance` is called.
2. It returns `self._instance` if it exists, otherwise it returns `None`.

## Changing it
### Changing the database path or kwargs
1. Modify the `db_path` argument when instantiating `VectorMemoryModule`.
2. Modify the `kwargs` dictionary passed during instantiation.
3. Ensure that any downstream code relying on the initialized state calls `initialize()` after providing the necessary context.

### Modifying initialization logic
1. Alter the condition within `initialize` that checks `getattr(self._instance, "scope_key", None) == scope_key` to change when an existing instance is reused versus when a new one is created.
2. Adjust the `try...except` block in `initialize` to change the error handling behavior when `VectorMemory` fails to start.

## Contracts & pitfalls
- The `initialize` method must be called before `get_instance` is relied upon to return a non-None value.
- Concurrent calls to `initialize` targeting different `scope_key` values are protected by `self._lock`.
- If `initialize` fails, `get_instance` will return `None` until a successful initialization occurs.
- The `llm` object passed to `initialize` must be an instance of `BaseModel` if reflection is expected to work correctly within `VectorMemory`.

## Configuration
No configuration.
