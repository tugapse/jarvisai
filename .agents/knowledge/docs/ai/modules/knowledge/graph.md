# KnowledgeGraph (`src/ai/modules/knowledge/graph.py`)

This file implements an in-memory, directed, labeled knowledge graph structure allowing for efficient querying of relationships between nodes.

## Look here to
- How to add or update a node with arbitrary attributes in the graph?
- How to find all direct neighbors or incoming sources for a given node?
- How to perform a pathfinding search between two nodes up to a specified depth?
- How to generate the Graphviz DOT representation of the current graph state?
- How to ensure that adding a relation does not create duplicate edges?

## Not here
- The definition of the overall system context or pipeline execution flow (see [__init__.md](/__init__.md)).
- Specific implementations of node attributes beyond simple key/value pairs.

## How it works
### Adding a Node
1. Call `add_node(node_id, **attributes)` to either create a new node or merge attributes into an existing one.

### Adding a Relation
1. Call `add_relation(src, relation, dst)`.
2. The function first checks `_edge_set` to ignore duplicates.
3. If new, it calls `add_node()` for both `src` and `dst` if they don't exist.
4. It updates the internal adjacency lists: `_out[src]` is appended with `(relation, dst)` and `_in[dst]` is appended with `(relation, src)`.
5. The edge is recorded in `_edge_set`.

### Finding a Path
1. Call `find_path(src, dst, max_depth)`.
2. If `src == dst`, returns `[src]`.
3. Initializes a queue with `(src, [src], 0)` and a `visited` set.
4. Iteratively dequeues the current state, checking if `depth >= max_depth`.
5. For each neighbor found via `_out`, if it is the `dst`, the path is returned immediately; otherwise, if not visited, it is added to `visited` and enqueued with incremented depth.
6. If the queue empties, `None` is returned.

### Generating DOT Output
1. Call `to_dot()`.
2. Initializes the DOT structure with standard graph definitions.
3. Iterates over all nodes in `self._nodes` to define nodes.
4. Calls `get_relations()` to iterate over all edges, formatting them as `"{src}" -> "{dst}" [label="{rel}"];`.
5. Returns the concatenated string.

## Changing it
### Modifying Pathfinding Logic
1. Adjust the `max_depth` parameter or the BFS logic within `find_path` to change search constraints.
2. If pathfinding needs to respect node attributes, modify the neighbor selection logic inside the `while queue:` loop in `find_path`.

### Changing Edge Storage Structure
1. Modify the initialization of `self._out`, `self._in`, or `self._edge_set` in `__init__`.
2. Update `add_relation` to correctly populate the new structure, ensuring `add_node` is called as a prerequisite for node existence.

## Contracts & pitfalls
- `add_relation` relies on `add_node` to ensure both source and destination nodes exist before an edge is recorded.
- `get_neighbors` and `get_incoming` correctly filter by `relation` only if the relation is explicitly provided; otherwise, all relations are returned.
- `find_path` is limited by `max_depth` and uses BFS, meaning it finds the shortest path in terms of edge count up to that depth.
- The graph is entirely in-memory; persistence logic is external to this component.

## Configuration
No configuration.
