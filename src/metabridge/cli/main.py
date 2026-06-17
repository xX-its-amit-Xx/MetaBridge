"""MetaBridge CLI — ingest, validate, trace, export, and serve."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path
from typing import Optional

import typer
from rich.console import Console
from rich.panel import Panel
from rich.tree import Tree
from rich import box

app = typer.Typer(
    name="metabridge",
    help="[bold green]MetaBridge[/] — metadata management for wet-lab and dry-lab workflows.",
    rich_markup_mode="rich",
    add_completion=False,
)
console = Console()

_ENTITY_TYPES = ["subject", "sample", "culture_batch", "library", "sequencing_run", "analysis_result"]


@app.command()
def ingest(
    file: Path = typer.Argument(..., help="CSV or XLSX file to ingest"),
    entity_type: str = typer.Option(..., "--type", "-t", help=f"Entity type. One of: {_ENTITY_TYPES}"),
    db_path: str = typer.Option("metabridge.db", "--db", "-d", help="SQLite database path"),
    dry_run: bool = typer.Option(False, "--dry-run", help="Validate only, do not write to DB"),
    created_by: str = typer.Option("cli_user", "--created-by", help="Username for audit trail"),
) -> None:
    """Ingest a CSV or XLSX file into the MetaBridge database."""
    if entity_type not in _ENTITY_TYPES:
        console.print(f"[red]Error:[/] Unknown entity type '{entity_type}'. Must be one of: {_ENTITY_TYPES}")
        raise typer.Exit(1)

    if not file.exists():
        console.print(f"[red]Error:[/] File not found: {file}")
        raise typer.Exit(1)

    from metabridge.ingestion import ingest_file
    from metabridge.ingestion.report import print_report
    from metabridge.ingestion.csv_parser import parse_csv, parse_xlsx
    from metabridge.ingestion.validator import _SCHEMA_MAP

    report = ingest_file(file, entity_type)
    print_report(report)

    if dry_run:
        console.print("[yellow]Dry-run mode — not writing to DB[/]")
        return

    if report.failed > 0:
        console.print(f"[yellow]Warning:[/] {report.failed} rows failed validation and will be skipped")

    suffix = file.suffix.lower()
    records = parse_csv(file) if suffix == ".csv" else parse_xlsx(file)
    for rec in records:
        if "created_by" not in rec or not rec.get("created_by"):
            rec["created_by"] = created_by

    schema_class, id_field = _SCHEMA_MAP[entity_type]

    from metabridge.storage.database import MetaBridgeDB
    db = MetaBridgeDB(db_path)

    _add_method_map = {
        "subject": db.add_subject,
        "sample": db.add_sample,
        "culture_batch": db.add_culture_batch,
        "library": db.add_library,
        "sequencing_run": db.add_sequencing_run,
        "analysis_result": db.add_analysis_result,
    }
    add_method = _add_method_map[entity_type]

    success_count = 0
    for idx, rec in enumerate(records):
        if idx < len(report.results) and report.results[idx].passed:
            try:
                obj = schema_class(**rec)
                add_method(obj)
                success_count += 1
            except Exception as exc:
                console.print(f"[red]Error inserting row {idx}:[/] {exc}")

    console.print(f"[green]Success:[/] {success_count} records written to {db_path}")


@app.command()
def validate(
    file: Path = typer.Argument(..., help="CSV or XLSX file to validate"),
    entity_type: str = typer.Option(..., "--type", "-t", help=f"Entity type. One of: {_ENTITY_TYPES}"),
    output: Optional[Path] = typer.Option(None, "--output", "-o", help="Write report to file"),
) -> None:
    """Validate a CSV or XLSX file without writing to the database."""
    from metabridge.ingestion import ingest_file
    from metabridge.ingestion.report import print_report

    report = ingest_file(file, entity_type)
    print_report(report)

    if output:
        output.write_text(report.summary_text(), encoding="utf-8")
        console.print(f"[green]Report written to:[/] {output}")

    if report.failed > 0:
        raise typer.Exit(1)


@app.command()
def trace(
    entity_id: str = typer.Argument(..., help="Entity ID to trace"),
    db_path: str = typer.Option("metabridge.db", "--db", help="SQLite database path"),
) -> None:
    """Trace the full provenance of an entity."""
    from metabridge.storage.database import MetaBridgeDB

    db = MetaBridgeDB(db_path)
    graph = db.build_provenance_graph()

    if entity_id not in graph:
        console.print(f"[red]Error:[/] Entity '{entity_id}' not found in provenance graph.")
        raise typer.Exit(1)

    result = graph.trace(entity_id)

    tree = Tree(f"[bold]Provenance of {entity_id}[/]")

    ancestors_branch = tree.add("[cyan]Ancestors (upstream)[/]")
    for n in result.get("ancestors", []):
        ancestors_branch.add(f"{n.entity_type}: {n.node_id}")

    self_nodes = result.get("self", [])
    if self_nodes:
        for n in self_nodes:
            tree.add(f"[bold yellow]Self[/]: {n.entity_type}: {n.node_id}")
    else:
        tree.add(f"[bold yellow]Self[/]: {entity_id}")

    descendants_branch = tree.add("[magenta]Descendants (downstream)[/]")
    for n in result.get("descendants", []):
        descendants_branch.add(f"{n.entity_type}: {n.node_id}")

    console.print(tree)

    contaminated = graph.contaminated_upstream(entity_id)
    if contaminated:
        lines = "\n".join(
            f"  • {n.node_id} ({n.entity_type}) — flag: {n.attributes.get('contamination_flag', 'unknown')}"
            for n in contaminated
        )
        console.print(
            Panel(
                f"[bold red]Contaminated upstream nodes detected:[/]\n{lines}",
                title="[red]Contamination Warning[/]",
                style="red",
                box=box.ROUNDED,
            )
        )


@app.command()
def export(
    db_path: str = typer.Option("metabridge.db", "--db", help="SQLite database path"),
    output_dir: Path = typer.Option(Path("export"), "--output", "-o", help="Output directory"),
    fmt: str = typer.Option("tsv", "--format", "-f", help="Export format: tsv or parquet"),
    entity_type: str = typer.Option("all", "--type", "-t", help="Entity type or 'all'"),
) -> None:
    """Export MetaBridge data to TSV or Parquet files."""
    from metabridge.storage.database import MetaBridgeDB
    from metabridge.export import export_all, export_entity

    db = MetaBridgeDB(db_path)
    output_dir.mkdir(parents=True, exist_ok=True)

    if entity_type == "all":
        written_files = export_all(db, output_dir, fmt)
    else:
        written_files = export_entity(db, entity_type, output_dir, fmt)

    console.print(f"[green]Exported {len(written_files)} file(s):[/]")
    for f in written_files:
        f = Path(f)
        size_kb = f.stat().st_size / 1024 if f.exists() else 0
        console.print(f"  {f}  ({size_kb:.1f} KB)")


@app.command()
def graph(
    db_path: str = typer.Option("metabridge.db", "--db", help="SQLite database path"),
    output: Path = typer.Option(Path("provenance_graph.png"), "--output", "-o", help="Output image path"),
    title: str = typer.Option("MetaBridge Provenance Graph", "--title", help="Graph title"),
) -> None:
    """Render the provenance graph to an image."""
    from metabridge.storage.database import MetaBridgeDB

    db = MetaBridgeDB(db_path)
    g = db.build_provenance_graph()

    if len(g) == 0:
        console.print("[yellow]No data in database yet[/]")
        return

    g.render(str(output), title)
    console.print(f"[green]Provenance graph written to:[/] {output}")


@app.command()
def serve(
    db_path: str = typer.Option("metabridge.db", "--db", help="SQLite database path"),
    port: int = typer.Option(8501, "--port", "-p", help="Streamlit server port"),
) -> None:
    """Launch the MetaBridge Streamlit dashboard."""
    app_path = Path(__file__).parent.parent / "dashboard" / "app.py"
    if not app_path.exists():
        console.print(f"[red]Error:[/] Dashboard not found at {app_path}")
        raise typer.Exit(1)

    console.print(f"[green]Starting MetaBridge dashboard on port {port}...[/]")
    subprocess.run(
        [
            sys.executable, "-m", "streamlit", "run",
            str(app_path),
            "--server.port", str(port),
            "--",
            "--db", db_path,
        ],
        check=False,
    )


def main() -> None:
    app()


if __name__ == "__main__":
    main()
