"""Tests for MetaBridge ingestion and validation."""
from __future__ import annotations

import csv
from pathlib import Path

import pytest

from metabridge.ingestion.csv_parser import parse_csv, parse_illumina_samplesheet
from metabridge.ingestion.validator import validate_records, ingest_file, _SCHEMA_MAP, ValidationReport
from metabridge.schemas import Subject


# ---------------------------------------------------------------------------
# ingest_file / ValidationReport tests
# ---------------------------------------------------------------------------

def test_validate_good_csv(good_subject_csv):
    """A well-formed subject CSV should produce 3 passed, 0 failed."""
    report = ingest_file(good_subject_csv, "subject")
    assert isinstance(report, ValidationReport)
    assert report.passed == 3
    assert report.failed == 0


def test_validate_bad_csv(bad_subject_csv):
    """A CSV with intentional errors must surface at least 3 failures out of 5 total."""
    report = ingest_file(bad_subject_csv, "subject")
    assert report.total == 5
    # Rows 1 (missing subject_id), 2 (bad date), 3 (invalid body_site), 4 (age out-of-range)
    # all fail — row 0 is valid.
    assert report.failed >= 3


def test_validation_report_summary_text(good_subject_csv):
    """summary_text() should mention the entity type and pass/fail counts."""
    report = ingest_file(good_subject_csv, "subject")
    text = report.summary_text()
    assert "subject" in text
    assert "Passed" in text or "passed" in text.lower()


# ---------------------------------------------------------------------------
# parse_csv tests
# ---------------------------------------------------------------------------

def test_parse_csv_strips_whitespace(tmp_path):
    """Headers with surrounding spaces must be stripped and normalised."""
    p = tmp_path / "spaced_headers.csv"
    # Write CSV with padded header names
    with open(p, "w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["  subject_id  ", "  study_id  "])
        writer.writerow(["SUBJ-W01", "STUDY-W01"])

    records = parse_csv(p)
    assert len(records) == 1
    # Headers should be stripped
    assert "subject_id" in records[0]
    assert "study_id" in records[0]


def test_parse_csv_bool_conversion(tmp_path):
    """'true'/'false'/'yes'/'no' cell values must be coerced to Python bool."""
    p = tmp_path / "bools.csv"
    with open(p, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=["anonymized"])
        writer.writeheader()
        writer.writerow({"anonymized": "true"})
        writer.writerow({"anonymized": "false"})
        writer.writerow({"anonymized": "yes"})
        writer.writerow({"anonymized": "no"})

    records = parse_csv(p)
    assert records[0]["anonymized"] is True
    assert records[1]["anonymized"] is False
    assert records[2]["anonymized"] is True
    assert records[3]["anonymized"] is False


# ---------------------------------------------------------------------------
# parse_illumina_samplesheet tests
# ---------------------------------------------------------------------------

_SAMPLESHEET_CONTENT = """\
[Header]
IEMFileVersion,5
Date,2024-02-01
[Reads]
151
151
[Settings]
Adapter,CTGTCTCTTATACACATCT
[Data]
Sample_ID,index,index2
LIB-001,ATCACG,CGATGT
LIB-002,CGATGT,ATCACG
"""


def test_illumina_samplesheet_parse(tmp_path):
    """parse_illumina_samplesheet must correctly split all four sections."""
    ss_path = tmp_path / "SampleSheet.csv"
    ss_path.write_text(_SAMPLESHEET_CONTENT, encoding="utf-8")

    result = parse_illumina_samplesheet(ss_path)

    # header section is a dict
    assert isinstance(result["header"], dict)
    assert result["header"].get("IEMFileVersion") == "5"

    # reads section parses both cycles as ints
    assert result["reads"] == [151, 151]

    # data section is a list of dicts with Sample_ID key
    assert isinstance(result["data"], list)
    assert len(result["data"]) >= 1
    assert "Sample_ID" in result["data"][0]
    assert result["data"][0]["Sample_ID"] == "LIB-001"
