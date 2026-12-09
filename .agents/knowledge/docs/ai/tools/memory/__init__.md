# Memory Tools (`ai/tools/memory/__init__.py`)

This file serves as the entry point for long-term memory tools, specifically registering memory functionalities like `query_memory`, `remember`, and `trigger_reflection`.

## Look here to
- How do I register a new memory tool within the `memory` category?
- Where is the ownership of the underlying memory store managed?
- What are the available long-term memory functions (`query_memory`, `remember`, `trigger_reflection`)?

## Not here
- The implementation details of the memory store itself: this is owned by the vector_memory module ([ai/modules/vector_memory.md](/ai/modules/vector_memory.md)).
- The overall AI system initialization: handled in [ai/__init__.md](/ai/__init__.md).

## How it works
Definitions only: no runtime flow. This file primarily acts as a registration point, indicating that memory tools are available under the `memory` category and are owned by the vector_memory module.

## Changing it
No extension points: change the code directly.

## Contracts & pitfalls
The memory tools registered here rely on the vector_memory module ([ai/modules/vector_memory.md](/ai/modules/vector_memory.md)) to own and manage the actual memory store.

## Configuration
No configuration.
