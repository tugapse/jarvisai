# KnowledgeGraph (`src/ai/modules/knowledge/graph.py`)

This file implements a lightweight, in-memory knowledge graph structure capable of storing labeled, directed nodes and edges.

## Look here to
- How do I add or update a node in the graph?
- How can I find all nodes connected to a specific node, either incoming or outgoing?
- What is the procedure for finding a path between two nodes using BFS?
- How do I generate the Graphviz DOT representation of the current graph state?
- How do I ensure that adding a relation does not create duplicate edges?

## Not here
- The overall system initialization or module loading logic ([__init__.md](/__init__.md)).

## How it works
### Adding a Node
1. Call `add_node(node_id, **attributes)` to either create a new node or merge attributes into an existing one.

### Adding a Relation
1. Call `add_relation(src, relation, dst)`.
2. The function first checks `self._edge_set` to ignore duplicates.
3. If new, it calls `add_node(src)` and `add_node(dst)` to ensure both nodes exist.
4. It updates the adjacency lists: `self._out[src]` and `self._in[dst]`.
5. The edge is added to `self._edge_set`.

### Finding a Path
1. Call `find_path(src, dst, max_depth)`.
2. If `src == dst`, returns `[src]`.
3. Initializes a queue with `(src, [src], 0)` and a `visited` set.
4. While the queue is not empty, it dequeues the current state.
5. If `depth >= max_depth`, it skips the node.
6. It iterates over neighbors in `self._out.get(current, [])`.
7. If a neighbor equals `dst`, the path is returned immediately.
8. If the neighbor is not visited, it is added to `visited` and enqueued with incremented depth.
9. If the queue empties, `None` is returned.

### Generating DOT Output
1. Call `to_dot()`.
2. Initializes the DOT string with graph headers.
3. Iterates over `self._nodes` to define all nodes.
4. Iterates over all edges retrieved via `get_relations()` to define directed edges with labels.
5. Appends the closing brace.

## Changing it
### Modifying Pathfinding Depth Limit
1. Locate `find_path` in `src/ai/modules/knowledge/graph.py`.
2. Change the default value of `max_depth` in the function signature.
3. Verify that any calling code respects the new depth limit or updates its own call parameters.

### Changing Edge Storage Mechanism
1. Modify the initialization of `self._edge_set` in `__init__`.
2. Update the logic within `add_relation` to reflect the new storage/checking mechanism.
3. Ensure `get_relations` still correctly iterates over the underlying structure to maintain backward compatibility for consumers.

## Contracts & pitfalls
- `add_relation` guarantees that nodes are created if they do not exist when an edge is added.
- The graph structure relies on `defaultdict` for `_out` and `_in`; accessing a non-existent node ID will return an empty list for adjacency lookups.
- `find_path` uses Breadth-First Search (BFS) and is strictly limited by `max_depth` (default 5).
- `to_dot` assumes all node IDs are valid strings and correctly formatted for Graphviz syntax.

## Configuration
No configuration.
