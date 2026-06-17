"""MetaBridge MCP server — exposes trace_sample and list_samples to AI agents.

Run as a standalone MCP server:
    python -m metabridge.mcp.tools

Or import generate_strainflow_samplesheet for StrainFlow integration.
"""
from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path
from typing import Any

try:
    from mcp.server.fastmcp import FastMCP
    MCP_AVAILABLE = True
except ImportError:
    MCP_AVAILABLE = False
    FastMCP = None  # type: ignore[assignment, misc]


if MCP_AVAILABLE:
    mcp_server = FastMCP("MetaBridge")

    @mcp_server.tool()
    def trace_sample(entity_id: str, db_path: str = "metabridge.db") -> dict[str, Any]:
        """Trace the full provenance of any MetaBridge entity by ID.

        Returns ancestors (where it came from), the entity itself, and
        descendants (what it produced). Also flags contaminated ancestors.
        """
        from metabridge.storage.database import MetaBridgeDB
        db = MetaBridgeDB(db_path)
        graph = db.build_provenance_graph()
        if entity_id not in graph:
            return {"error": f"Entity '{entity_id}' not found in provenance graph."}
        trace = graph.trace(entity_id)
        contaminated = graph.contaminated_upstream(entity_id)
        return {
            "entity_id": entity_id,
            "ancestors": [
                {"id": n.node_id, "type": n.entity_type, "attributes": n.attributes}
                for n in trace["ancestors"]
            ],
            "self": [
                {"id": n.node_id, "type": n.entity_type, "attributes": n.attributes}
                for n in trace["self"]
            ],
            "descendants": [
                {"id": n.node_id, "type": n.entity_type, "attributes": n.attributes}
                for n in trace["descendants"]
            ],
            "contaminated_ancestors": [
                {
                    "id": n.node_id,
                    "type": n.entity_type,
                    "contamination_flag": n.attributes.get("contamination_flag"),
                    "contamination_notes": n.attributes.get("contamination_notes"),
                }
                for n in contaminated
            ],
            "contamination_warning": len(contaminated) > 0,
        }

    @mcp_server.tool()
    def list_samples(
        db_path: str = "metabridge.db",
        subject_id: str | None = None,
        body_site: str | None = None,
        contaminated_only: bool = False,
    ) -> dict[str, Any]:
        """List samples and culture batches with optional filters.

        Args:
            db_path: Path to MetaBridge SQLite database.
            subject_id: Filter samples by subject ID.
            body_site: Filter samples by body site.
            contaminated_only: If True, return only contaminated culture batches.
        """
        from metabridge.storage.database import MetaBridgeDB
        db = MetaBridgeDB(db_path)
        samples = db.list_samples(subject_id=subject_id)
        batches = db.list_culture_batches()
        if body_site:
            samples = [s for s in samples if s.body_site == body_site]
        if contaminated_only:
            batches = [
                b for b in batches
                if b.contamination_flag in ("suspected_contamination", "confirmed_contamination")
            ]
        return {
            "samples": [
                {
                    "sample_id": s.sample_id,
                    "subject_id": s.subject_id,
                    "collection_date": s.collection_date,
                    "body_site": s.body_site,
                    "sample_type": s.sample_type,
                    "storage_condition": s.storage_condition,
                }
                for s in samples
            ],
            "culture_batches": [
                {
                    "batch_id": b.batch_id,
                    "sample_id": b.sample_id,
                    "organism_name": b.organism_name,
                    "ncbi_taxon_id": b.ncbi_taxon_id,
                    "contamination_flag": b.contamination_flag,
                    "contamination_notes": b.contamination_notes,
                }
                for b in batches
            ],
            "total_samples": len(samples),
            "total_batches": len(batches),
        }


def generate_strainflow_samplesheet(
    db: "MetaBridgeDB",
    output_path: Path,
) -> Path:
    """Generate a StrainFlow-compatible sample sheet from MetaBridge data.

    StrainFlow expects columns:
        sample_id, organism, batch_id, library_id, run_id, library_type,
        barcode_sequence, notes

    Links: Library -> CultureBatch -> Sample to populate all fields.
    Libraries not linked to a culture batch are excluded.
    """
    import json as _json
    import pandas as pd
    from metabridge.storage.database import MetaBridgeDB  # noqa: F401 — imported for type check

    libraries = db.list_libraries()
    runs = db.list_sequencing_runs()

    # Build run_id lookup: library_id -> run_id
    lib_to_run: dict[str, str] = {}
    for run in runs:
        try:
            lib_ids = _json.loads(run.library_ids_json)
        except Exception:
            lib_ids = []
        for lid in lib_ids:
            lib_to_run[lid] = run.run_id

    rows = []
    for lib in libraries:
        if not lib.batch_id:
            continue
        batch = db.get_culture_batch(lib.batch_id)
        if batch is None:
            continue
        sample = db.get_sample(batch.sample_id) if batch.sample_id else None
        rows.append({
            "sample_id": sample.sample_id if sample else "",
            "organism": batch.organism_name,
            "batch_id": lib.batch_id,
            "library_id": lib.library_id,
            "run_id": lib_to_run.get(lib.library_id, ""),
            "library_type": lib.library_type,
            "barcode_sequence": lib.barcode_sequence or "",
            "notes": lib.notes or "",
        })

    df = pd.DataFrame(rows, columns=[
        "sample_id", "organism", "batch_id", "library_id", "run_id",
        "library_type", "barcode_sequence", "notes",
    ])
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(output_path, index=False)
    return output_path


if __name__ == "__main__":
    if not MCP_AVAILABLE:
        print("mcp package not installed. Run: pip install mcp", file=sys.stderr)
        sys.exit(1)
    mcp_server.run()
