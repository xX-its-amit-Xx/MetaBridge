"""Provenance graph: directed lineage tracking for MetaBridge entities.

The chain is: Subject -> Sample -> CultureBatch -> Library -> SequencingRun -> AnalysisResult
A Library can be derived from either a Sample or a CultureBatch (or both).
Edges go parent -> child (derived_from direction).
"""
from __future__ import annotations

import datetime
import json
from dataclasses import dataclass, field
from typing import Any

import matplotlib
matplotlib.use('Agg')  # non-interactive backend for server environments
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
import networkx as nx


@dataclass
class ProvenanceNode:
    node_id: str
    entity_type: str  # one of: Subject, Sample, CultureBatch, Library, SequencingRun, AnalysisResult
    attributes: dict[str, Any] = field(default_factory=dict)
    created_by: str = "unknown"
    created_at: datetime.datetime = field(default_factory=datetime.datetime.utcnow)


class ProvenanceGraph:
    def __init__(self) -> None:
        self._graph: nx.DiGraph = nx.DiGraph()

    def add_node(self, node: ProvenanceNode) -> None:
        """Add node to DiGraph. Store all dataclass fields as node attributes."""
        self._graph.add_node(
            node.node_id,
            entity_type=node.entity_type,
            attributes=node.attributes,
            created_by=node.created_by,
            created_at=node.created_at,
        )

    def add_edge(self, parent_id: str, child_id: str, relationship: str = "derived_from") -> None:
        """Add directed edge parent_id -> child_id with relationship attribute.

        Raises KeyError if either node_id is not in the graph.
        """
        if parent_id not in self._graph:
            raise KeyError(
                f"Parent node '{parent_id}' not found in provenance graph. "
                f"Add the node before creating edges."
            )
        if child_id not in self._graph:
            raise KeyError(
                f"Child node '{child_id}' not found in provenance graph. "
                f"Add the node before creating edges."
            )
        self._graph.add_edge(parent_id, child_id, relationship=relationship)

    def _node_from_graph(self, node_id: str) -> ProvenanceNode:
        """Internal. Reconstruct a ProvenanceNode from graph node attributes."""
        attrs = self._graph.nodes[node_id]
        created_at = attrs.get("created_at")
        if created_at is None:
            created_at = datetime.datetime.utcnow()
        elif isinstance(created_at, str):
            try:
                created_at = datetime.datetime.fromisoformat(created_at)
            except ValueError:
                created_at = datetime.datetime.utcnow()
        return ProvenanceNode(
            node_id=node_id,
            entity_type=attrs.get("entity_type", ""),
            attributes=attrs.get("attributes", {}),
            created_by=attrs.get("created_by", "unknown"),
            created_at=created_at,
        )

    def ancestors(self, node_id: str) -> list[ProvenanceNode]:
        """'Where did this come from?' Returns all ancestor nodes sorted by topological order."""
        ancestor_ids = nx.ancestors(self._graph, node_id)
        if not ancestor_ids:
            return []
        # Build subgraph of ancestors + node, get topological order, filter to ancestors only
        subgraph = self._graph.subgraph(ancestor_ids | {node_id})
        topo_order = list(nx.topological_sort(subgraph))
        # Exclude the node itself, return only ancestors in topo order (earliest/most upstream first)
        return [self._node_from_graph(nid) for nid in topo_order if nid in ancestor_ids]

    def descendants(self, node_id: str) -> list[ProvenanceNode]:
        """'What did this produce?' Returns all descendant nodes in topological order."""
        descendant_ids = nx.descendants(self._graph, node_id)
        if not descendant_ids:
            return []
        subgraph = self._graph.subgraph(descendant_ids | {node_id})
        topo_order = list(nx.topological_sort(subgraph))
        # Exclude the node itself, return only descendants (closest first in topo order)
        return [self._node_from_graph(nid) for nid in topo_order if nid in descendant_ids]

    def trace(self, node_id: str) -> dict[str, list[ProvenanceNode]]:
        """Returns {'ancestors': [...], 'self': [node], 'descendants': [...]}.

        Raises KeyError if node_id not in graph.
        """
        if node_id not in self._graph:
            raise KeyError(
                f"Node '{node_id}' not found in provenance graph."
            )
        return {
            "ancestors": self.ancestors(node_id),
            "self": [self._node_from_graph(node_id)],
            "descendants": self.descendants(node_id),
        }

    def path(self, source_id: str, target_id: str) -> list[ProvenanceNode]:
        """Returns nodes on the shortest path from source_id to target_id.

        Raises nx.NetworkXNoPath if no path exists.
        Raises KeyError if either node not in graph.
        """
        if source_id not in self._graph:
            raise KeyError(f"Source node '{source_id}' not found in provenance graph.")
        if target_id not in self._graph:
            raise KeyError(f"Target node '{target_id}' not found in provenance graph.")
        node_ids = nx.shortest_path(self._graph, source=source_id, target=target_id)
        return [self._node_from_graph(nid) for nid in node_ids]

    def contaminated_upstream(self, node_id: str) -> list[ProvenanceNode]:
        """Traverses all ancestors and returns those with a contamination flag."""
        _CONTAMINATION_FLAGS = {"suspected_contamination", "confirmed_contamination"}
        ancestor_nodes = self.ancestors(node_id)
        return [
            node for node in ancestor_nodes
            if node.attributes.get("contamination_flag") in _CONTAMINATION_FLAGS
        ]

    def to_dict(self) -> dict[str, Any]:
        """Serialize the graph as a dictionary with nodes and edges."""

        def _serialize_value(v: Any) -> Any:
            if isinstance(v, datetime.datetime):
                return v.isoformat()
            if isinstance(v, dict):
                return {dk: _serialize_value(dv) for dk, dv in v.items()}
            if isinstance(v, list):
                return [_serialize_value(item) for item in v]
            return v

        nodes = []
        for n, attrs in self._graph.nodes(data=True):
            serialized = {k: _serialize_value(v) for k, v in attrs.items()}
            nodes.append({"id": n, **serialized})

        edges = []
        for u, v, attrs in self._graph.edges(data=True):
            serialized = {k: _serialize_value(v_) for k, v_ in attrs.items()}
            edges.append({"from": u, "to": v, **serialized})

        return {"nodes": nodes, "edges": edges}

    def render(self, output_path: str, title: str = "MetaBridge Provenance Graph") -> None:
        """Render the full provenance graph to a PNG file."""
        _CONTAMINATION_FLAGS = {"suspected_contamination", "confirmed_contamination"}
        COLOR_SCHEME = {
            "Subject": "steelblue",
            "Sample": "seagreen",
            "CultureBatch": "coral",
            "Library": "mediumpurple",
            "SequencingRun": "goldenrod",
            "AnalysisResult": "slategray",
        }

        pos = nx.spring_layout(self._graph, seed=42, k=2.5)

        fig, ax = plt.subplots(figsize=(14, 10))

        # Group nodes by entity_type
        type_to_nodes: dict[str, list[str]] = {}
        for node_id, attrs in self._graph.nodes(data=True):
            entity_type = attrs.get("entity_type", "Unknown")
            type_to_nodes.setdefault(entity_type, []).append(node_id)

        # Draw nodes grouped by entity_type
        for entity_type, node_ids in type_to_nodes.items():
            color = COLOR_SCHEME.get(entity_type, "lightgray")

            # Determine edge colors for contaminated nodes
            node_edgecolors = []
            node_linewidths = []
            for nid in node_ids:
                node_attrs = self._graph.nodes[nid]
                flag = node_attrs.get("attributes", {}).get("contamination_flag")
                if flag in _CONTAMINATION_FLAGS:
                    node_edgecolors.append("red")
                    node_linewidths.append(3)
                else:
                    node_edgecolors.append("white")
                    node_linewidths.append(1)

            nx.draw_networkx_nodes(
                self._graph,
                pos,
                nodelist=node_ids,
                node_color=color,
                node_size=800,
                edgecolors=node_edgecolors,
                linewidths=node_linewidths,
                ax=ax,
            )

        # Draw edges
        nx.draw_networkx_edges(
            self._graph,
            pos,
            arrows=True,
            arrowsize=20,
            edge_color="gray",
            alpha=0.7,
            ax=ax,
        )

        # Draw labels
        nx.draw_networkx_labels(
            self._graph,
            pos,
            font_size=8,
            font_weight="bold",
            ax=ax,
        )

        # Build legend
        legend_patches = [
            mpatches.Patch(color=color, label=entity_type)
            for entity_type, color in COLOR_SCHEME.items()
        ]
        # Add contamination indicator to legend
        legend_patches.append(
            mpatches.Patch(
                edgecolor="red",
                facecolor="white",
                linewidth=2,
                label="Contaminated (suspected/confirmed)",
            )
        )
        ax.legend(handles=legend_patches, loc="upper left", fontsize=8, framealpha=0.9)

        ax.set_title(title, fontsize=14, fontweight="bold")
        ax.axis("off")
        plt.tight_layout()
        plt.savefig(output_path, dpi=150, bbox_inches="tight")
        plt.close()  # IMPORTANT: prevent memory leaks in Streamlit

    def __len__(self) -> int:
        return self._graph.number_of_nodes()

    def __contains__(self, node_id: str) -> bool:
        return node_id in self._graph

    def __repr__(self) -> str:
        return f"ProvenanceGraph(nodes={len(self)}, edges={self._graph.number_of_edges()})"
