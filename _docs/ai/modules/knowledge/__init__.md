## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| **knowledge** | [ai/modules/knowledge/__init__.py](/ai/modules/knowledge/__init__.py) |

This component serves as the primary entry point and aggregation point for all knowledge-related functionalities within the system. Its core responsibility is to manage the ingestion, storage, and retrieval of domain knowledge, handling both structured (component JSON) and unstructured (Markdown) documentation. It orchestrates the loading of data from configured or externally fed sources into a searchable index structure.

Architecturally, this package acts as a high-level service layer for knowledge management. It coordinates the interaction between the data definition (`SourceSpec` from [ai/modules/knowledge/sources.md]), the persistent storage mechanism ([ai/modules/knowledge/store.md]), and the underlying graph structure ([ai/modules/knowledge/graph.md]) to provide a unified knowledge base to other parts of the application.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `KnowledgeGraph` | Class | Manages the graph structure used for knowledge representation. |
| `KnowledgeStore` | Class | Handles the persistence and retrieval of knowledge data. |
| `SourceSpec` | Class | Defines the specification for a knowledge source. |
| `resolve_sources` | Function | Resolves and processes defined knowledge sources. |
| `agent_allowed_sources` | Function | Determines which sources are permissible for agent consumption. |

## 3. Implementation Details & Side Effects
- **Core Logic:** This file primarily acts as an aggregation point, importing and exposing key classes and functions from its submodules. It defines the public interface for the knowledge module.
- **Side Effects:** None.
- **Error Handling:** None.

## 4. Dependencies & Configuration
**Environment & Configuration:**
No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** None.
- **Internal:** [ai/modules/knowledge/graph.py](/ai/modules/knowledge/graph.py), [ai/modules/knowledge/sources.py](/ai/modules/knowledge/sources.py), [ai/modules/knowledge/store.py](/ai/modules/knowledge/store.py).
