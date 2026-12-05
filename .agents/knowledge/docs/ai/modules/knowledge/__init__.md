# Knowledge Module Entry Point (`ai/modules/knowledge/__init__.py`)

This file serves as the public interface for the knowledge system, aggregating core components for graph storage, source resolution, and the knowledge store itself.

## Look here to
- access the main `KnowledgeGraph` implementation
- use `resolve_sources` to process configured knowledge sources
- check which sources are permitted for an agent via `agent_allowed_sources`
- instantiate the `KnowledgeStore` for persistence and retrieval

## Not here
- The detailed implementation of the graph structure: see [ai/modules/knowledge/graph.md](/ai/modules/knowledge/graph.md).
- The logic for defining and resolving source specifications: see [ai/modules/knowledge/sources.md](/ai/modules/knowledge/sources.md).
- The persistence and retrieval logic of the store: see [ai/modules/knowledge/store.md](/ai/modules/knowledge/store.md).

## How it works
### Initialization and Export
The module exposes the primary classes and functions (`KnowledgeGraph`, `KnowledgeStore`, `SourceSpec`, `resolve_sources`, `agent_allowed_sources`) by importing them from their respective submodules, making them available under the package namespace.

## Changing it
No extension points: change the code directly.

## Contracts & pitfalls
- The exposed symbols (`KnowledgeGraph`, `KnowledgeStore`, etc.) are the canonical access points for the knowledge system components.
- Changes to internal dependencies in submodules must be reflected here if the public interface needs modification.

## Configuration
No configuration.
