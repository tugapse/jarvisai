## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| KnowledgeGraph | [modules/knowledge/graph.py](/modules/knowledge/graph.py) |

This component implements a lightweight, in-memory knowledge graph structure designed to store entities (nodes) and the relationships (labeled, directed edges) between them. Its primary responsibility is to provide efficient methods for querying graph topology, such as finding neighbors, incoming sources, and executing pathfinding algorithms.

This class serves as a core data model within the application's knowledge representation layer. It allows other services, such as those potentially found in [ai/modules/knowledge/graph.py](/modules/knowledge/graph.py) or other graph-consuming components, to model complex relationships between concepts or entities in a structured, queryable manner.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `KnowledgeGraph` | Class | Manages the storage and querying of nodes and labeled, directed edges. |
| `add_node(node_id: str, **attributes) -> str` | Method | Adds a node with specified attributes or updates an existing one. Returns the node ID. |
| `get_node(node_id: str) -> Optional[Dict[str, Any]]` | Method | Retrieves the attribute dictionary for a given node ID, or None if not found. |
| `has_node(node_id: str) -> bool` | Method | Checks for the existence of a node by its ID. |
| `nodes() -> Dict[str, Dict[str, Any]]` | Method | Returns a dictionary containing all nodes and their attributes. |
| `add_relation(src: str, relation: str, dst: str) -> Tuple[str, str, str]` | Method | Adds a directed, labeled edge from `src` to `dst`. Creates nodes if they do not exist. |
| `get_relations(src: Optional[str] = None) -> List[Tuple[str, str, str]]` | Method | Returns all edges, or only those originating from `src`, formatted as (src, relation, dst). |
| `get_neighbors(node_id: str, relation: Optional[str] = None) -> List[str]` | Method | Returns a list of destination nodes reachable from `node_id`, optionally filtered by a specific relation. |
| `get_incoming(node_id: str, relation: Optional[str] = None) -> List[str]` | Method | Returns a list of source nodes pointing to `node_id`, optionally filtered by a specific relation. |
| `edges_out(node_id: str) -> List[Tuple[str, str]]` | Method | Returns a list of (relation, destination) tuples for edges leaving `node_id`. |
| `edges_in(node_id: str) -> List[Tuple[str, str]]` | Method | Returns a list of (relation, source) tuples for edges arriving at `node_id`. |
| `find_path(src: str, dst: str, max_depth: int = 5) -> Optional[List[str]]` | Method | Performs a Breadth-First Search to find the shortest path between two nodes up to a specified depth. |
| `to_dot() -> str` | Method | Generates a string representation of the graph in the Graphviz DOT language format. |
| `__repr__()` | Method | Provides a developer-friendly string representation of the graph instance. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The graph utilizes four internal data structures: `_nodes` (for node attributes), `_out` and `_in` (two adjacency lists for O(degree) traversal), and `_edge_set` (a set to ensure unique edges). Pathfinding is implemented using a standard Breadth-First Search (BFS) algorithm managed via a `deque`.
- **Side Effects:** None. The component operates entirely in memory and does not interact with external systems.
- **Error Handling:** The `find_path` method handles cases where no path exists by returning `None`. Other methods gracefully handle missing nodes or edges by returning empty lists or `None` as appropriate.

## 4. Dependencies & Configuration
**Environment & Configuration:**
No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `collections`, `typing`
- **Internal:** None