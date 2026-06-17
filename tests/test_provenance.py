"""Tests for MetaBridge provenance graph."""
from __future__ import annotations

import datetime
import os
from pathlib import Path

import pytest
import networkx as nx

from metabridge.provenance.graph import ProvenanceGraph, ProvenanceNode


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _node(node_id: str, entity_type: str = "Subject", **attrs) -> ProvenanceNode:
    """Create a ProvenanceNode with optional extra attributes."""
    return ProvenanceNode(
        node_id=node_id,
        entity_type=entity_type,
        attributes=attrs,
        created_by="tester",
    )


def _chain_graph() -> ProvenanceGraph:
    """Build a simple Subject -> Sample -> CultureBatch chain."""
    g = ProvenanceGraph()
    g.add_node(_node("SUBJ-001", "Subject"))
    g.add_node(_node("SAMP-001", "Sample"))
    g.add_node(_node("CB-001", "CultureBatch"))
    g.add_edge("SUBJ-001", "SAMP-001")
    g.add_edge("SAMP-001", "CB-001")
    return g


def _full_chain() -> ProvenanceGraph:
    """Build a full Subject->Sample->CB->Library->Run->AR chain."""
    g = ProvenanceGraph()
    for nid, etype in [
        ("SUBJ-001", "Subject"),
        ("SAMP-001", "Sample"),
        ("CB-001", "CultureBatch"),
        ("L-001", "Library"),
        ("RUN-001", "SequencingRun"),
        ("AR-001", "AnalysisResult"),
    ]:
        g.add_node(_node(nid, etype))
    g.add_edge("SUBJ-001", "SAMP-001")
    g.add_edge("SAMP-001", "CB-001")
    g.add_edge("CB-001", "L-001")
    g.add_edge("L-001", "RUN-001")
    g.add_edge("RUN-001", "AR-001")
    return g


# ---------------------------------------------------------------------------
# Basic node / edge tests
# ---------------------------------------------------------------------------

def test_add_node():
    """Added node must appear in the graph."""
    g = ProvenanceGraph()
    g.add_node(_node("SUBJ-001"))
    assert "SUBJ-001" in g


def test_add_edge():
    """After adding an edge, the underlying DiGraph must record it."""
    g = ProvenanceGraph()
    g.add_node(_node("SUBJ-001"))
    g.add_node(_node("SAMP-001", "Sample"))
    g.add_edge("SUBJ-001", "SAMP-001")
    assert g._graph.has_edge("SUBJ-001", "SAMP-001")


def test_add_edge_missing_node_raises():
    """Adding an edge to a non-existent node must raise KeyError."""
    g = ProvenanceGraph()
    g.add_node(_node("SUBJ-001"))
    with pytest.raises(KeyError):
        g.add_edge("SUBJ-001", "GHOST-NODE")


# ---------------------------------------------------------------------------
# Ancestry / descendant traversal
# ---------------------------------------------------------------------------

def test_ancestors():
    """ancestors() on CB-001 must include both SUBJ-001 and SAMP-001."""
    g = _chain_graph()
    ancestor_ids = [n.node_id for n in g.ancestors("CB-001")]
    assert "SUBJ-001" in ancestor_ids
    assert "SAMP-001" in ancestor_ids


def test_descendants():
    """descendants() on SUBJ-001 must include SAMP-001 and CB-001."""
    g = _chain_graph()
    desc_ids = [n.node_id for n in g.descendants("SUBJ-001")]
    assert "SAMP-001" in desc_ids
    assert "CB-001" in desc_ids


# ---------------------------------------------------------------------------
# trace()
# ---------------------------------------------------------------------------

def test_trace():
    """trace() must return keys ancestors/self/descendants with correct self node."""
    g = _full_chain()
    result = g.trace("L-001")
    assert set(result.keys()) == {"ancestors", "self", "descendants"}
    assert result["self"][0].node_id == "L-001"
    ancestor_ids = [n.node_id for n in result["ancestors"]]
    assert "SUBJ-001" in ancestor_ids
    desc_ids = [n.node_id for n in result["descendants"]]
    assert "RUN-001" in desc_ids


# ---------------------------------------------------------------------------
# contaminated_upstream()
# ---------------------------------------------------------------------------

def test_contaminated_upstream():
    """A confirmed-contamination ancestor must be returned by contaminated_upstream."""
    g = ProvenanceGraph()
    g.add_node(_node("SUBJ-001", "Subject"))
    g.add_node(_node("SAMP-001", "Sample"))
    # contaminated batch
    g.add_node(ProvenanceNode(
        node_id="CB-CONTAM",
        entity_type="CultureBatch",
        attributes={"contamination_flag": "confirmed_contamination"},
        created_by="tester",
    ))
    g.add_node(_node("LIB-001", "Library"))
    g.add_edge("SUBJ-001", "SAMP-001")
    g.add_edge("SAMP-001", "CB-CONTAM")
    g.add_edge("CB-CONTAM", "LIB-001")

    flagged = g.contaminated_upstream("LIB-001")
    flagged_ids = [n.node_id for n in flagged]
    assert "CB-CONTAM" in flagged_ids


def test_not_contaminated_upstream():
    """Clean ancestors must not be returned by contaminated_upstream."""
    g = _chain_graph()  # no contamination attributes
    result = g.contaminated_upstream("CB-001")
    assert result == []


# ---------------------------------------------------------------------------
# render()
# ---------------------------------------------------------------------------

def test_render(tmp_path):
    """render() must produce a non-empty PNG file."""
    g = _chain_graph()
    out = str(tmp_path / "graph.png")
    g.render(out)
    assert os.path.exists(out)
    assert os.path.getsize(out) > 0


# ---------------------------------------------------------------------------
# Dunder / utility methods
# ---------------------------------------------------------------------------

def test_len():
    """__len__ must reflect the number of nodes."""
    g = ProvenanceGraph()
    for nid in ("A", "B", "C"):
        g.add_node(_node(nid))
    assert len(g) == 3


def test_contains():
    """__contains__ must return True for existing nodes and False for absent ones."""
    g = ProvenanceGraph()
    g.add_node(_node("X"))
    assert "X" in g
    assert "Y" not in g


def test_to_dict():
    """to_dict() must return a dict with 'nodes' and 'edges' keys."""
    g = ProvenanceGraph()
    g.add_node(_node("SUBJ-001", "Subject"))
    g.add_node(_node("SAMP-001", "Sample"))
    g.add_edge("SUBJ-001", "SAMP-001")

    d = g.to_dict()
    assert "nodes" in d
    assert "edges" in d
    assert len(d["nodes"]) == 2
    assert len(d["edges"]) == 1
