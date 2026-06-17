"""Validate MetaBridge records against Pydantic schemas and produce reports."""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Type

from pydantic import BaseModel, ValidationError
from rich.console import Console
from rich.table import Table
from rich import box
from rich.panel import Panel

from metabridge.schemas import (
    Subject,
    Sample,
    CultureBatch,
    Library,
    SequencingRun,
    AnalysisResult,
)
from metabridge.ingestion.csv_parser import parse_csv, parse_xlsx

# ---------------------------------------------------------------------------
# Data classes
# ---------------------------------------------------------------------------


@dataclass
class ValidationResult:
    """Outcome of validating a single record.

    Attributes:
        row_index: 0-based index of the record in the source data.
        entity_type: Name of the entity type (e.g. "subject").
        record_id: Value of the ID field extracted from the record, or None.
        passed: True if the record passed schema validation.
        errors: List of formatted error strings ("field_path: message").
    """

    row_index: int
    entity_type: str
    record_id: str | None
    passed: bool
    errors: list[str]


@dataclass
class ValidationReport:
    """Aggregated results for a batch of validated records.

    Attributes:
        entity_type: Name of the entity type that was validated.
        total: Total number of records processed.
        passed: Number of records that passed validation.
        failed: Number of records that failed validation.
        results: Per-row :class:`ValidationResult` objects.
    """

    entity_type: str
    total: int
    passed: int
    failed: int
    results: list[ValidationResult] = field(default_factory=list)

    # ------------------------------------------------------------------
    # Public helpers
    # ------------------------------------------------------------------

    def summary_text(self) -> str:
        """Return a human-readable multi-line summary of this report.

        Returns:
            Multi-line string with pass/fail counts and failure details.
        """
        pct = (self.passed / self.total * 100) if self.total else 0.0
        lines = [
            f"ValidationReport for {self.entity_type}",
            f"  Total:  {self.total}",
            f"  Passed: {self.passed} ({pct:.1f}%)",
            f"  Failed: {self.failed}",
        ]
        if self.failed:
            lines.append("")
            lines.append("Failures:")
            for r in self.failed_rows():
                id_label = f"id={r.record_id}" if r.record_id is not None else "id=?"
                for err in r.errors:
                    lines.append(f"  Row {r.row_index} ({id_label}): {err}")
        return "\n".join(lines)

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-serialisable dictionary representation.

        Returns:
            Dict containing ``entity_type``, ``total``, ``passed``,
            ``failed``, and ``results`` (list of per-row dicts).
        """
        return {
            "entity_type": self.entity_type,
            "total": self.total,
            "passed": self.passed,
            "failed": self.failed,
            "results": [
                {
                    "row_index": r.row_index,
                    "entity_type": r.entity_type,
                    "record_id": r.record_id,
                    "passed": r.passed,
                    "errors": r.errors,
                }
                for r in self.results
            ],
        }

    def failed_rows(self) -> list[ValidationResult]:
        """Return only the results that failed validation.

        Returns:
            Filtered list of :class:`ValidationResult` where ``passed`` is False.
        """
        return [r for r in self.results if not r.passed]


# ---------------------------------------------------------------------------
# Schema map
# ---------------------------------------------------------------------------

_SCHEMA_MAP: dict[str, tuple[type[BaseModel], str]] = {
    "subject": (Subject, "subject_id"),
    "sample": (Sample, "sample_id"),
    "culture_batch": (CultureBatch, "batch_id"),
    "library": (Library, "library_id"),
    "sequencing_run": (SequencingRun, "run_id"),
    "analysis_result": (AnalysisResult, "result_id"),
}

# ---------------------------------------------------------------------------
# Core functions
# ---------------------------------------------------------------------------


def validate_records(
    records: list[dict[str, Any]],
    schema_class: type[BaseModel],
    entity_type: str,
    id_field: str = "id",
) -> ValidationReport:
    """Validate a list of raw record dicts against a Pydantic schema.

    Args:
        records: Raw records, typically produced by :func:`parse_csv` or
            :func:`parse_xlsx`.
        schema_class: Pydantic model class to validate against.
        entity_type: Human-readable label for the entity type.
        id_field: Name of the field that holds each record's primary ID.

    Returns:
        :class:`ValidationReport` summarising pass/fail for every row.
    """
    results: list[ValidationResult] = []
    passed_count = 0
    failed_count = 0

    for i, record in enumerate(records):
        record_id_raw = record.get(id_field)
        record_id = str(record_id_raw) if record_id_raw is not None else None

        try:
            schema_class.model_validate(record)
            results.append(
                ValidationResult(
                    row_index=i,
                    entity_type=entity_type,
                    record_id=record_id,
                    passed=True,
                    errors=[],
                )
            )
            passed_count += 1
        except ValidationError as exc:
            error_messages: list[str] = []
            for err in exc.errors():
                loc_parts = [str(part) for part in err["loc"]]
                loc_str = " -> ".join(loc_parts) if loc_parts else "(root)"
                error_messages.append(f"{loc_str}: {err['msg']}")

            results.append(
                ValidationResult(
                    row_index=i,
                    entity_type=entity_type,
                    record_id=record_id,
                    passed=False,
                    errors=error_messages,
                )
            )
            failed_count += 1

    return ValidationReport(
        entity_type=entity_type,
        total=len(records),
        passed=passed_count,
        failed=failed_count,
        results=results,
    )


def print_report(report: ValidationReport) -> None:
    """Print a rich-formatted validation report to the console.

    Renders a table with one row per validated record, colour-coded by
    pass/fail status, followed by a summary panel.

    Args:
        report: The :class:`ValidationReport` to display.
    """
    import sys
    # Force UTF-8 on Windows legacy consoles to avoid cp1252 encode errors.
    console = Console(file=open(sys.stdout.fileno(), mode="w", encoding="utf-8", closefd=False))

    table = Table(
        title=f"Validation Report — {report.entity_type}",
        box=box.ROUNDED,
        show_lines=True,
    )
    table.add_column("Row", style="dim", justify="right", no_wrap=True)
    table.add_column("ID", no_wrap=True)
    table.add_column("Status", justify="center", no_wrap=True)
    table.add_column("Errors")

    for result in report.results:
        row_str = str(result.row_index)
        id_str = result.record_id or ""
        if result.passed:
            status_str = "[green]✓ PASS[/green]"
            errors_str = ""
        else:
            status_str = "[red]✗ FAIL[/red]"
            joined = "; ".join(result.errors)
            errors_str = joined[:120] + ("…" if len(joined) > 120 else "")

        table.add_row(row_str, id_str, status_str, errors_str)

    console.print(table)

    # Summary panel
    pct = (report.passed / report.total * 100) if report.total else 0.0
    summary_lines = (
        f"Total: {report.total}   "
        f"Passed: [green]{report.passed}[/green] ({pct:.1f}%)   "
        f"Failed: [red]{report.failed}[/red]"
    )
    console.print(Panel(summary_lines, title="Summary", expand=False))


def ingest_file(path: Path, entity_type: str) -> ValidationReport:
    """Parse a file and validate its records against the matching schema.

    Supported formats: ``.csv``, ``.xlsx``.

    Args:
        path: Path to the sample-sheet file.
        entity_type: One of the keys in :data:`_SCHEMA_MAP`
            (``"subject"``, ``"sample"``, ``"culture_batch"``,
            ``"library"``, ``"sequencing_run"``, ``"analysis_result"``).

    Returns:
        :class:`ValidationReport` from validating every row in the file.

    Raises:
        ValueError: If *entity_type* is not recognised or the file suffix is
            not supported.
        FileNotFoundError: If *path* does not exist (propagated from parser).
    """
    if entity_type not in _SCHEMA_MAP:
        valid = ", ".join(sorted(_SCHEMA_MAP.keys()))
        raise ValueError(
            f"Unknown entity_type {entity_type!r}. Must be one of: {valid}"
        )

    suffix = path.suffix.lower()
    if suffix == ".csv":
        records = parse_csv(path, entity_type=entity_type)
    elif suffix in (".xlsx", ".xls"):
        records = parse_xlsx(path, entity_type=entity_type)
    else:
        raise ValueError(
            f"Unsupported file format {suffix!r}. Expected .csv or .xlsx"
        )

    schema_class, id_field = _SCHEMA_MAP[entity_type]
    report = validate_records(
        records,
        schema_class=schema_class,
        entity_type=entity_type,
        id_field=id_field,
    )
    print_report(report)
    return report
