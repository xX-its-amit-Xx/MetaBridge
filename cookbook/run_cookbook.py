#!/usr/bin/env python
"""MetaBridge cookbook — skin microbiome study end-to-end pipeline demonstration.

Run from the MetaBridge root:
    python cookbook/run_cookbook.py
"""
from __future__ import annotations

import sys
import traceback
from pathlib import Path

# Ensure src/ is on the path if MetaBridge is not installed as a package
ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "src"))

from metabridge.ingestion.csv_parser import parse_csv, parse_illumina_samplesheet
from metabridge.ingestion.validator import validate_records, print_report, _SCHEMA_MAP
from metabridge.schemas import SequencingRun, AnalysisResult
from metabridge.storage.database import MetaBridgeDB
from metabridge.storage.export import export_to_tsv
from metabridge.provenance.graph import ProvenanceGraph, ProvenanceNode

INPUTS = Path(__file__).parent / "inputs"
OUTPUTS = Path(__file__).parent / "outputs"
OUTPUTS.mkdir(exist_ok=True)

# ---------------------------------------------------------------------------
# Output helpers
# ---------------------------------------------------------------------------
try:
    from rich.console import Console
    from rich.panel import Panel

    _console = Console()

    def _print(msg: str = "") -> None:
        _console.print(msg)

    def _panel(msg: str, title: str = "", style: str = "bold green") -> None:
        _console.print(Panel(msg, title=title, border_style=style))

except ImportError:
    def _print(msg: str = "") -> None:  # type: ignore[misc]
        print(msg)

    def _panel(msg: str, title: str = "", style: str = "") -> None:  # type: ignore[misc]
        print(f"\n{'=' * 60}")
        if title:
            print(f"  {title}")
            print("=" * 60)
        print(msg)
        print("=" * 60)


# ---------------------------------------------------------------------------
# Ingest order and DB method mapping
# ---------------------------------------------------------------------------
_INGEST_ORDER = [
    ("subjects.csv",       "subject"),
    ("samples.csv",        "sample"),
    ("culture_batches.csv","culture_batch"),
    ("libraries.csv",      "library"),
]

_ADD_METHOD: dict[str, str] = {
    "subject":       "add_subject",
    "sample":        "add_sample",
    "culture_batch": "add_culture_batch",
    "library":       "add_library",
}

_validation_report_parts: list[str] = []
_summary: dict[str, dict[str, int]] = {}


def _ingest_file(filename: str, entity_type: str, db: MetaBridgeDB) -> tuple[int, int]:
    """Parse, validate, and ingest one CSV. Returns (n_passed, n_failed)."""
    _print(f"\n--- Ingesting {filename} ---")

    filepath = INPUTS / filename
    records = parse_csv(filepath)

    for rec in records:
        rec.setdefault("created_by", "cookbook_run")

    if entity_type not in _SCHEMA_MAP:
        _print(f"  [WARN] No schema for '{entity_type}' — skipping.")
        return 0, 0

    schema_class, id_field = _SCHEMA_MAP[entity_type]
    report = validate_records(records, schema_class, entity_type, id_field)

    # Capture report text
    _validation_report_parts.append(report.summary_text())

    # Print to stdout
    print_report(report)

    # Ingest valid rows
    add_method = getattr(db, _ADD_METHOD[entity_type], None)
    ingested = 0
    extra_failures = 0
    if add_method is not None:
        for result in report.results:
            if result.passed:
                raw = records[result.row_index]
                try:
                    model_obj = schema_class.model_validate(raw)
                    add_method(model_obj)
                    ingested += 1
                except Exception as exc:
                    _print(f"  [ERROR] Could not store row {result.row_index}: {exc}")
                    extra_failures += 1

    effective_pass = report.passed - extra_failures
    _print(f"  Stored {ingested} valid records to DB.")
    return effective_pass, report.failed + extra_failures


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
def main() -> None:
    _print("=" * 60)
    _print("MetaBridge Cookbook: Skin Microbiome Study")
    _print("=" * 60)

    # ── Initialise DB ────────────────────────────────────────────────────────
    db_path = OUTPUTS / "metabridge.db"
    _print(f"\nInitialising MetaBridgeDB at: {db_path}")
    db = MetaBridgeDB(str(db_path))

    # ── Ingest CSVs ──────────────────────────────────────────────────────────
    total_passed = 0
    total_failed = 0

    for filename, entity_type in _INGEST_ORDER:
        try:
            n_pass, n_fail = _ingest_file(filename, entity_type, db)
            _summary[entity_type] = {"passed": n_pass, "failed": n_fail}
            total_passed += n_pass
            total_failed += n_fail
        except FileNotFoundError:
            _print(f"  [ERROR] File not found: {INPUTS / filename}")
        except Exception as exc:
            _print(f"  [ERROR] Failed to ingest {filename}: {exc}")
            traceback.print_exc()

    # ── Parse Illumina SampleSheet ───────────────────────────────────────────
    _print("\n--- Parsing Illumina SampleSheet ---")
    try:
        ss = parse_illumina_samplesheet(INPUTS / "SampleSheet.csv")
        header = ss.get("header", {})
        data = ss.get("data", [])
        _print(f"  Header fields: {list(header.keys())}")
        _print(f"  Instrument:   {header.get('Instrument Type', 'N/A')}")
        _print(f"  Run date:     {header.get('Date', 'N/A')}")
        _print(f"  Data rows:    {len(data)}")
        for row in data:
            _print(f"    {row.get('Sample_ID', '?')}  {row.get('Sample_Name', '')}")
    except Exception as exc:
        _print(f"  [ERROR] Could not parse SampleSheet: {exc}")

    # ── Ingest SequencingRun ─────────────────────────────────────────────────
    _print("\n--- Ingesting SequencingRun (RUN-2024-001) ---")
    try:
        run = SequencingRun(
            run_id="RUN-2024-001",
            platform="illumina",
            instrument_model="NovaSeq 6000",
            run_date="2024-03-15",
            library_ids=["LIB-001", "LIB-002", "LIB-003", "LIB-004", "LIB-005", "LIB-006"],
            flowcell_id="H5WNKDSX5",
            read_length="2x150bp",
            total_reads=300_000_000,
            q30_percent=94.2,
            created_by="cookbook_run",
        )
        db.add_sequencing_run(run)
        _print("  SequencingRun RUN-2024-001 stored.")
    except Exception as exc:
        _print(f"  [ERROR] Could not store SequencingRun: {exc}")
        traceback.print_exc()

    # ── Ingest AnalysisResult ────────────────────────────────────────────────
    _print("\n--- Ingesting AnalysisResult (AR-2024-001) ---")
    try:
        result = AnalysisResult(
            result_id="AR-2024-001",
            run_id="RUN-2024-001",
            pipeline_name="nf-core/mag",
            pipeline_version="2.5.4",
            analysis_date="2024-03-20",
            output_path="outputs/nfcore_mag_results",
            qc_passed=True,
            summary_stats={
                "mapped_reads_pct": 87.3,
                "n50": 45231,
                "total_contigs": 1823,
                "completeness_pct": 92.1,
            },
            created_by="cookbook_run",
        )
        db.add_analysis_result(result)
        _print("  AnalysisResult AR-2024-001 stored.")
    except Exception as exc:
        _print(f"  [ERROR] Could not store AnalysisResult: {exc}")
        traceback.print_exc()

    # ── Build provenance graph ───────────────────────────────────────────────
    _print("\n--- Building Provenance Graph ---")
    g: ProvenanceGraph | None = None
    graph_nodes = 0
    graph_edges = 0
    try:
        g = db.build_provenance_graph()
        graph_nodes = len(g)
        graph_edges = g._graph.number_of_edges()
        _print(f"  Graph built: {graph_nodes} nodes, {graph_edges} edges")
    except Exception as exc:
        _print(f"  [ERROR] Could not build provenance graph: {exc}")
        traceback.print_exc()

    # ── Trace LIB-003 ────────────────────────────────────────────────────────
    _print("\n--- Tracing LIB-003 ---")
    if g is not None and "LIB-003" in g:
        try:
            trace = g.trace("LIB-003")
            anc: list[ProvenanceNode] = trace["ancestors"]
            desc: list[ProvenanceNode] = trace["descendants"]
            _print(f"  Ancestors ({len(anc)}):")
            for n in anc:
                _print(f"    {n.entity_type}: {n.node_id}")
            _print(f"  Descendants ({len(desc)}):")
            for n in desc:
                _print(f"    {n.entity_type}: {n.node_id}")
            contaminated = g.contaminated_upstream("LIB-003")
            if contaminated:
                _print(f"  [WARN] Contaminated ancestors: {[n.node_id for n in contaminated]}")
            else:
                _print("  No contaminated ancestors — LIB-003 provenance is clean.")
        except Exception as exc:
            _print(f"  [ERROR] Trace failed: {exc}")
            traceback.print_exc()
    elif g is not None:
        _print("  LIB-003 not found in provenance graph.")

    # ── Trace SAMP-008 (contamination scenario) ──────────────────────────────
    _print("\n--- Tracing SAMP-008 (contamination scenario) ---")
    if g is not None and "SAMP-008" in g:
        try:
            trace8 = g.trace("SAMP-008")
            anc8: list[ProvenanceNode] = trace8["ancestors"]
            desc8: list[ProvenanceNode] = trace8["descendants"]
            _print("  Ancestors (upstream):")
            for n in anc8:
                _print(f"    {n.entity_type}: {n.node_id}")
            _print(f"  Self: Sample: SAMP-008")
            _print("  Descendants (downstream):")
            for n in desc8:
                flag = n.attributes.get("contamination_flag", "")
                flag_str = f"  [⚠ {flag}]" if flag and flag != "clean" else ""
                _print(f"    {n.entity_type}: {n.node_id}{flag_str}")

            # Check if CB-008 has any library descendants
            cb008_desc = g.descendants("CB-008") if "CB-008" in g else []
            if cb008_desc:
                _print(f"  CB-008 downstream nodes: {[n.node_id for n in cb008_desc]}")
            else:
                _print(
                    "  CB-008 has NO downstream nodes — contamination chain stopped "
                    "at the culture batch (batch discarded before library prep)."
                )

            contaminated8 = g.contaminated_upstream("SAMP-008")
            if contaminated8:
                _panel(
                    "\n".join(
                        f"  {n.node_id} ({n.attributes.get('contamination_flag')})"
                        for n in contaminated8
                    ),
                    title="Contamination Warning",
                    style="bold red",
                )
        except Exception as exc:
            _print(f"  [ERROR] Trace failed for SAMP-008: {exc}")
            traceback.print_exc()
    elif g is not None:
        _print("  SAMP-008 not found in provenance graph.")

    # ── Render provenance graph ──────────────────────────────────────────────
    _print("\n--- Rendering Provenance Graph ---")
    render_path = OUTPUTS / "provenance_graph.png"
    if g is not None and graph_nodes > 0:
        try:
            g.render(str(render_path), "Skin Microbiome Study Provenance")
            _print(f"  Graph rendered to {render_path}")
        except Exception as exc:
            _print(f"  [WARN] Could not render graph: {exc}")
    else:
        _print("  Skipped — graph is empty or not built.")

    # ── Export to TSV ────────────────────────────────────────────────────────
    _print("\n--- Exporting to TSV ---")
    export_dir = OUTPUTS / "metadata_export"
    export_dir.mkdir(exist_ok=True)
    exported_files: list[Path] = []
    try:
        exported_files = export_to_tsv(db, export_dir)
        for f in exported_files:
            size_kb = f.stat().st_size / 1024
            _print(f"  Wrote: {f.name}  ({size_kb:.1f} KB)")
    except Exception as exc:
        _print(f"  [ERROR] Export failed: {exc}")
        traceback.print_exc()

    # ── Write validation report ──────────────────────────────────────────────
    val_report_path = OUTPUTS / "validation_report.txt"
    try:
        val_report_path.write_text(
            "\n\n".join(_validation_report_parts), encoding="utf-8"
        )
        _print(f"\n  Validation report written to: {val_report_path}")
    except Exception as exc:
        _print(f"  [ERROR] Could not write validation report: {exc}")

    # ── Count contaminated batches ───────────────────────────────────────────
    contaminated_batches = 0
    try:
        for b in db.list_culture_batches():
            if b.contamination_flag not in ("clean", "not_assessed", "", None):
                contaminated_batches += 1
    except Exception:
        pass

    # ── Write run_summary.txt ────────────────────────────────────────────────
    summary_path = OUTPUTS / "run_summary.txt"
    lines = [
        "MetaBridge Cookbook Run Summary",
        "=" * 40,
        "",
        "Ingestion Results",
        "-" * 20,
        f"  Subjects:        {_summary.get('subject',{}).get('passed',0)} ingested, "
        f"{_summary.get('subject',{}).get('failed',0)} failed",
        f"  Samples:         {_summary.get('sample',{}).get('passed',0)} ingested, "
        f"{_summary.get('sample',{}).get('failed',0)} failed",
        f"  Culture batches: {_summary.get('culture_batch',{}).get('passed',0)} ingested, "
        f"{_summary.get('culture_batch',{}).get('failed',0)} failed",
        f"  Libraries:       {_summary.get('library',{}).get('passed',0)} ingested, "
        f"{_summary.get('library',{}).get('failed',0)} failed",
        "",
        "Contamination",
        "-" * 20,
        f"  Contaminated culture batches: {contaminated_batches}",
        "",
        "Provenance Graph",
        "-" * 20,
        f"  Nodes: {graph_nodes}",
        f"  Edges: {graph_edges}",
        "",
        "Export Files",
        "-" * 20,
        *[f"  {f}" for f in exported_files],
        "",
        f"Database:          {db_path}",
        f"Validation report: {val_report_path}",
    ]
    try:
        summary_path.write_text("\n".join(lines), encoding="utf-8")
        _print(f"  Run summary written to: {summary_path}")
    except Exception as exc:
        _print(f"  [ERROR] Could not write run summary: {exc}")

    # ── Final summary ────────────────────────────────────────────────────────
    _print("\n" + "=" * 60)
    _print("Cookbook run complete.")
    _print("=" * 60)
    _print(
        f"  Total records validated: {total_passed + total_failed} "
        f"({total_passed} passed, {total_failed} failed)"
    )
    _print(f"  Contaminated culture batches: {contaminated_batches}")
    _print(f"  Provenance graph: {graph_nodes} nodes, {graph_edges} edges")
    _print(f"  Outputs written to: {OUTPUTS}")
    _print("=" * 60)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        _print("\nAborted by user.")
        sys.exit(1)
    except Exception as exc:
        _print(f"\n[FATAL] Unhandled exception: {exc}")
        traceback.print_exc()
        sys.exit(2)
