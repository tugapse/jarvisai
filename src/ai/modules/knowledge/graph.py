from __future__ import annotations

from collections import defaultdict, deque
from typing import Any, Dict, List, Optional, Set, Tuple


class KnowledgeGraph:
    """
    Lightweight in-memory knowledge graph with labeled, directed edges.

    Nodes carry free-form attributes. Edges are kept in two adjacency lists (outgoing and
    incoming) so both "what does X use" and "who uses X" are O(degree).
    """
    def __init__(self) -> None:
        """Initializes the KnowledgeGraph structure."""
        self._nodes: Dict[str, Dict[str, Any]] = {}
        self._out: Dict[str, List[Tuple[str, str]]] = defaultdict(list)
        self._in: Dict[str, List[Tuple[str, str]]] = defaultdict(list)
        self._edge_set: Set[Tuple[str, str, str]] = set()

    # --- nodes ---
    def add_node(self, node_id: str, **attributes) -> str:
        """
        Adds or updates a node; attributes are merged.

        Args:
            node_id: The unique identifier for the node.
            **attributes: Arbitrary keyword arguments to serve as node attributes.

        Returns:
            The node_id that was added or updated.
        """
        node = self._nodes.setdefault(node_id, {})
        if attributes:
            node.update(attributes)
        return node_id

    def get_node(self, node_id: str) -> Optional[Dict[str, Any]]:
        """
        Retrieves the attributes dictionary for a given node ID.

        Args:
            node_id: The ID of the node to retrieve.

        Returns:
            A dictionary containing the node's attributes, or None if the node does not exist.
        """
        return self._nodes.get(node_id)

    def has_node(self, node_id: str) -> bool:
        """
        Checks if a node with the given ID exists in the graph.

        Args:
            node_id: The ID of the node to check.

        Returns:
            True if the node exists, False otherwise.
        """
        return node_id in self._nodes

    def nodes(self) -> Dict[str, Dict[str, Any]]:
        """
        Returns a dictionary containing all nodes and their attributes in the graph.

        Returns:
            A dictionary mapping node IDs to their attribute dictionaries.
        """
        return self._nodes

    # --- edges ---
    def add_relation(self, src: str, relation: str, dst: str) -> Tuple[str, str, str]:
        """
        Adds a directed, labeled edge (created nodes when missing). Duplicates are ignored.

        Args:
            src: The source node ID.
            relation: The label describing the relationship (e.g., "USES", "IS_PART_OF").
            dst: The destination node ID.

        Returns:
            A tuple representing the added edge: (src, relation, dst).
        """
        edge = (src, relation, dst)
        if edge in self._edge_set:
            return edge
        self.add_node(src)
        self.add_node(dst)
        self._out[src].append((relation, dst))
        self._in[dst].append((relation, src))
        self._edge_set.add(edge)
        return edge

    def get_relations(self, src: Optional[str] = None) -> List[Tuple[str, str, str]]:
        """
        Retrieves all edges in the graph, or only those originating from a specific source node.

        Args:
            src: Optional. If provided, only edges starting at this node are returned.

        Returns:
            A list of tuples, where each tuple is (source, relation, destination).
        """
        if src is None:
            return [(s, rel, d) for s, edges in self._out.items() for rel, d in edges]
        return [(src, rel, d) for rel, d in self._out.get(src, [])]

    def get_neighbors(self, node_id: str, relation: Optional[str] = None) -> List[str]:
        """
        Gets the target nodes (neighbors) of edges leaving node_id, optionally filtered by relation.

        Args:
            node_id: The ID of the node whose outgoing edges are being queried.
            relation: Optional. If provided, only neighbors connected by this specific relation are returned.

        Returns:
            A list of destination node IDs.
        """
        return [d for rel, d in self._out.get(node_id, []) if relation is None or rel == relation]

    def get_incoming(self, node_id: str, relation: Optional[str] = None) -> List[str]:
        """
        Gets the source nodes (predecessors) of edges arriving at node_id, optionally filtered by relation.

        Args:
            node_id: The ID of the node whose incoming edges are being queried.
            relation: Optional. If provided, only sources connected by this specific relation are returned.

        Returns:
            A list of source node IDs.
        """
        return [s for rel, s in self._in.get(node_id, []) if relation is None or rel == relation]

    def edges_out(self, node_id: str) -> List[Tuple[str, str]]:
        """
        Returns a list of all outgoing edges from the specified node.

        Args:
            node_id: The ID of the node.

        Returns:
            A list of tuples, where each tuple is (relation, destination_id).
        """
        return list(self._out.get(node_id, []))

    def edges_in(self, node_id: str) -> List[Tuple[str, str]]:
        """
        Returns a list of all incoming edges to the specified node.

        Args:
            node_id: The ID of the node.

        Returns:
            A list of tuples, where each tuple is (relation, source_id).
        """
        return list(self._in.get(node_id, []))

    def find_path(self, src: str, dst: str, max_depth: int = 5) -> Optional[List[str]]:
        """
        Performs a Breadth-First Search (BFS) to find the shortest path between two nodes.

        Args:
            src: The starting node ID.
            dst: The target node ID.
            max_depth: The maximum number of steps allowed in the path. Defaults to 5.

        Returns:
            A list of node IDs representing the path from src to dst, or None if no path is found within max_depth.
        """
        if src == dst:
            return [src]
        visited = {src}
        queue = deque([(src, [src], 0)])
        while queue:
            current, path, depth = queue.popleft()
            if depth >= max_depth:
                continue
            for _, neighbor in self._out.get(current, []):
                if neighbor == dst:
                    return path + [dst]
                if neighbor not in visited:
                    visited.add(neighbor)
                    queue.append((neighbor, path + [neighbor], depth + 1))
        return None

    def to_dot(self) -> str:
        """
        Generates the Graphviz DOT language representation of the entire graph.

        Returns:
            A string containing the DOT language definition.
        """
        lines = ["digraph KnowledgeGraph {", '  node [shape=ellipse];']
        for node_id in self._nodes:
            lines.append(f'  "{node_id}";')
        for src, rel, dst in self.get_relations():
            lines.append(f'  "{src}" -> "{dst}" [label="{rel}"];')
        lines.append("}")
        return "\n".join(lines)

    def __repr__(self) -> str:
        """
        Returns a developer-friendly string representation of the graph instance.

        Returns:
            A string summarizing the number of nodes and edges.
        """
        return f"KnowledgeGraph(nodes={len(self._nodes)}, edges={len(self._edge_set)})"