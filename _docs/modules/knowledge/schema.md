## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| Knowledge Schema | /modules/knowledge/schema.py |

This component defines the strict data contracts (schemas) used to represent knowledge extracted from source code files. It utilizes Pydantic models to enforce structure for components, their associated vector memory, graph representations (nodes and edges), and metadata. The primary responsibility is to validate and structure the JSON documents produced by the `code/extract-knowledge` task.

This file serves as the core data model layer for the knowledge graph system. It dictates how information gathered about a piece of code—such as its dependencies, side effects, and semantic summary—is organized before being consumed by downstream services like the [ComponentDoc](/modules/knowledge/schema.md) processor.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `ComponentInfo` | Class | Defines metadata for a single code component, including its name, source path, and documentation path. |
| `VectorInfo` | Class | Holds the semantic summary associated with a component's vector representation. |
| `GraphNode` | Class | Represents a node within the knowledge graph, identified by an ID and labeled by its type. |
| `GraphEdge` | Class | Represents a directed relationship between two nodes, typically indicating a dependency. |
| `ComponentMeta` | Class | Stores high-level metadata about a component, such as environment variables it uses or if it has side effects. |
| `ComponentDoc` | Class | The root data structure that aggregates all information about a single component: its info, vector memory, graph structure, and metadata. |
| `parse_component` | Function | Takes a raw dictionary and validates it against the `ComponentDoc` schema, raising an error if validation fails. |
| `looks_like_component` | Function | Performs a quick, shallow check to determine if an arbitrary JSON object conforms to the basic structure of a knowledge document. |
| `path_key` | Function | Normalizes a file path (handling OS differences, extensions, and prefixes) into a canonical, consistent key used across the system. |
| `relative_key` | Function | Calculates the canonical path key of a given path relative to a specified root path. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The module implements several data validation and path normalization routines. `path_key` strips file extensions and standardizes path separators (`\` to `/`) to create a consistent identifier for files across different systems. `relative_key` uses `os.path.relpath` to determine the relative path before applying the normalization logic.
- **Side Effects:** None. The module performs data validation and string manipulation.
- **Error Handling:** `ComponentInfo._not_empty` raises a `ValueError` if `source_path` is empty or whitespace. `relative_key` uses a `try...except ValueError` block to gracefully handle cases where paths cannot be reliably resolved using `os.path.relpath`.

## 4. Dependencies & Configuration
**Environment & Configuration:**
No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `os`, `re`, `typing`, `pydantic`.
- **Internal:** None.