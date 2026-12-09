# Knowledge Module Entry Point (`ai/modules/knowledge/__init__.py`)

This file serves as the primary entry point for the knowledge system, aggregating core components for graph construction, source resolution, and the knowledge store.

## Look here to
- How do I access the `KnowledgeGraph` or `KnowledgeStore` from other parts of the system?
- Where is the logic for determining which sources an agent is allowed to use (`agent_allowed_sources`)?
- How are external data sources specified and resolved (`SourceSpec`, `resolve_sources`)?

## Not here
- The detailed implementation of the graph structure: see [ai/modules/knowledge/graph.md](/ai/modules/knowledge/graph.md).
- The specific logic for resolving source specifications: see [ai/modules/knowledge/sources.md](/ai/modules/knowledge/sources.md).
- The internal mechanics of storing and retrieving knowledge: see [ai/modules/knowledge/store.md](/ai/modules/knowledge/store.md).

## How it works
Definitions only: no runtime flow. This file exposes the main classes and functions (`KnowledgeGraph`, `KnowledgeStore`, `SourceSpec`, `resolve_sources`, `agent_allowed_sources`) for use across the knowledge module.

## Changing it
No extension points: change the code directly.

## Contracts & pitfalls
The exposed symbols (`KnowledgeGraph`, `KnowledgeStore`, `SourceSpec`, `resolve_sources`, `agent_allowed_sources`) are the public contract for the knowledge subsystem. Changes to these signatures will affect all consumers.

## Configuration
No configuration.
