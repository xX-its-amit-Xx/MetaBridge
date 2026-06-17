"""Ingestion layer: parse CSV/XLSX inputs and validate against schemas."""

from metabridge.ingestion.csv_parser import parse_csv, parse_xlsx, parse_illumina_samplesheet
from metabridge.ingestion.validator import (
    ValidationReport,
    ValidationResult,
    validate_records,
    ingest_file,
    print_report,
)

__all__ = [
    "parse_csv",
    "parse_xlsx",
    "parse_illumina_samplesheet",
    "ValidationReport",
    "ValidationResult",
    "validate_records",
    "ingest_file",
    "print_report",
]
