## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| KnowledgeGraph | /ai/modules/knowledge/graph.py |

This component implements a lightweight, in-memory knowledge graph structure designed to store entities (nodes) and the relationships (labeled, directed edges) between them. Its primary responsibility is to provide efficient methods for adding, querying, and traversing this graph structure, supporting both forward and backward relationship lookups.

This class serves as a core data structure within the application, functioning as a graph service. It allows other components, such as those potentially found in [__init__.md](/__init__.md), to model complex relationships between data points or concepts. It encapsulates the entire graph state, managing nodes and edges internally.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `KnowledgeGraph` | Class | Manages the collection of nodes and directed, labeled edges. |
| `add_node(node_id: str, **attributes) -> str` | Method | Adds a node identified by `node_id`, merging any provided attributes into its record. Returns the node ID. |
| `get_node(node_id: str) -> Optional[Dict[str, Any]]` | Method | Retrieves the attribute dictionary for a specific node ID, or `None` if it does not exist. |
| `has_node(node_id: str) -> bool` | Method | Checks if a node with the given `node_id` is present in the graph. |
| `nodes() -> Dict[str, Dict[str, Any]]` | Method | Returns a dictionary containing all nodes and their associated attributes. |
| `add_relation(src: str, relation: str, dst: str) -> Tuple[str, str, str]` | Method | Adds a directed, labeled edge from `src` to `dst` with the specified `relation`. Automatically creates nodes if they are missing. Returns the edge tuple. |
| `get_relations(src: Optional[str] = None) -> List[Tuple[str, str, str]]` | Method | Retrieves all edges in the graph, or only those originating from the specified `src`. |
| `get_neighbors(node_id: str, relation: Optional[str] = None) -> List[str]` | Method | Returns a list of destination nodes connected by edges leaving `node_id`, optionally filtered by a specific `relation`. |
| `get_incoming(node_id: str, relation: Optional[str] = None) -> List[str]` | Method | Returns a list of source nodes connected by edges arriving at `node_id`, optionally filtered by a specific `relation`. |
| `edges_out(node_id: str) -> List[Tuple[str, str]]` | Method | Returns a list of (relation, destination) tuples for all edges leaving `node_id`. |
| `edges_in(node_id: str) -> List[Tuple[str, str]]` | Method | Returns a list of (relation, source) tuples for all edges arriving at `node_id`. |
| `find_path(src: str, dst: str, max_depth: int = 5) -> Optional[List[str]]` | Method | Performs a Breadth-First Search to find the shortest path between `src` and `dst` up to `max_depth` steps. Returns the path as a list of node IDs or `None`. |
| `to_dot() -> str` | Method | Generates a string representation of the entire graph in the Graphviz DOT language format. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The graph uses two adjacency lists (`_out` and `_in`) to ensure that both outgoing and incoming edge lookups are efficient (O(degree)). Node attributes are stored in a dictionary, allowing for flexible, free-form data association. Pathfinding is implemented using a standard Breadth-First Search (BFS) algorithm constrained by `max_depth`.
- **Side Effects:** None. The graph operates entirely in memory.
- **Error Handling:** The `find_path` method handles cases where no path exists by returning `None`. Other methods gracefully handle missing nodes or edges by returning empty lists or `None` as appropriate.

## 4. Dependencies & Configuration
**Environment & Configuration:**
No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `collections`, `typing`
- **Internal:** None
