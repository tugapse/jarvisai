# Knowledge Tools Module (`ai/tools/knowledge/__init__.py`)

This file serves as the entry point for the knowledge tools category, registering functionality related to searching the knowledge base, symbols, and documentation.

## Look here to
- How do I register a new tool within the knowledge category?
- Where is the primary knowledge store owned and managed?
- What is the designated module responsible for owning the knowledge store?

## Not here
- The specific implementation details of searching the knowledge base: handled by the knowledge module ([ai/modules/knowledge/__init__.md](/ai/modules/knowledge/__init__.md)).
- The overall structure of the AI system: defined in [ai/__init__.md](/ai/__init__.md).

## How it works
Definitions only: no runtime flow. This file registers the knowledge tools category, indicating that the knowledge module ([ai/modules/knowledge/__init__.md](/ai/modules/knowledge/__init__.md)) owns the store.

## Changing it
No extension points: change the code directly.

## Contracts & pitfalls
The knowledge tools category is registered by the knowledge module ([ai/modules/knowledge/__init__.md](/ai/modules/knowledge/__init__.md)), which is responsible for owning the underlying store.

## Configuration
No configuration.
