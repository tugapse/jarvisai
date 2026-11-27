## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| **__init__.py** | [/modules/knowledge/__init__.py](/modules/knowledge/__init__.py) |

This component serves as the primary entry point and aggregation point for the project's knowledge management system. Its core responsibility is to expose the necessary classes and functions that allow agents to interact with structured and unstructured knowledge bases. It facilitates the loading and management of knowledge derived from various sources.

Architecturally, this module acts as a facade, consolidating interfaces from deeper components. It exposes the `KnowledgeGraph` and `KnowledgeStore` for data persistence and querying, alongside utility functions like `resolve_sources` and `agent_allowed_sources` which manage the ingestion pipeline defined by `SourceSpec` from the [ai.modules.knowledge.sources](/ai/modules/knowledge/sources.md) module.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `KnowledgeGraph` | Class | Represents the graph structure used to store interconnected knowledge entities. |
| `KnowledgeStore` | Class | Handles the persistence and retrieval operations for the knowledge base. |
| `SourceSpec` | Class | Defines the specification for a knowledge source. |
| `resolve_sources` | Function | Resolves a list of source specifications into actionable source objects. |
| `agent_allowed_sources` | Function | Determines which sources are permitted for use by agents based on system configuration. |

## 3. Implementation Details & Side Effects
- **Core Logic:** This file primarily aggregates and re-exports symbols from submodules (`graph`, `sources`, `store`). It defines the public contract for the knowledge system by listing all accessible entities in `__all__`.
- **Side Effects:** None.
- **Error Handling:** None.

## 4. Dependencies & Configuration
**Environment & Configuration:**
No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** None.
- **Internal:** [KnowledgeGraph](/ai/modules/knowledge/graph.md), [SourceSpec](/ai/modules/knowledge/sources.md), [resolve_sources](/ai/modules/knowledge/sources.md), [agent_allowed_sources](/ai/modules/knowledge/sources.md), [KnowledgeStore](/ai/modules/knowledge/store.md).