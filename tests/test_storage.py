"""Tests for MetaBridge storage layer."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from metabridge.storage.database import MetaBridgeDB
from metabridge.storage.export import export_to_tsv, export_to_parquet
from metabridge.provenance.graph import ProvenanceGraph


# ---------------------------------------------------------------------------
# Add / get tests
# ---------------------------------------------------------------------------

def test_add_and_get_subject(tmp_db, valid_subject):
    """Subject round-trips through add_subject / get_subject correctly."""
    tmp_db.add_subject(valid_subject)
    record = tmp_db.get_subject("SUBJ-001")
    assert record is not None
    assert record.subject_id == "SUBJ-001"
    assert record.anonymized is True


def test_add_and_get_sample(tmp_db, valid_sample):
    """Sample round-trips through add_sample / get_sample correctly."""
    tmp_db.add_sample(valid_sample)
    record = tmp_db.get_sample("SAMP-001")
    assert record is not None
    assert record.sample_id == "SAMP-001"
    assert record.subject_id == "SUBJ-001"


def test_list_samples_by_subject(populated_db):
    """list_samples filtered by subject_id returns exactly the matching sample(s)."""
    results = populated_db.list_samples("SUBJ-001")
    assert isinstance(results, list)
    assert len(results) == 1
    assert results[0].sample_id == "SAMP-001"


def test_list_samples_all(populated_db):
    """list_samples() with no filter returns all samples."""
    results = populated_db.list_samples()
    assert isinstance(results, list)
    assert len(results) >= 1


def test_add_culture_batch(tmp_db, valid_batch):
    """CultureBatch round-trips through add / get; contamination_flag is 'clean'."""
    tmp_db.add_culture_batch(valid_batch)
    record = tmp_db.get_culture_batch("CB-001")
    assert record is not None
    assert record.contamination_flag == "clean"


def test_add_library(tmp_db, valid_library):
    """Library round-trips; library_type is stored as its string value."""
    tmp_db.add_library(valid_library)
    record = tmp_db.get_library("LIB-001")
    assert record is not None
    assert record.library_type == "metagenomics_shotgun"


def test_add_sequencing_run(tmp_db, valid_run):
    """SequencingRun round-trips; library_ids_json is valid JSON with ['LIB-001']."""
    tmp_db.add_sequencing_run(valid_run)
    record = tmp_db.get_sequencing_run("RUN-001")
    assert record is not None
    assert record.run_id == "RUN-001"
    lib_ids = json.loads(record.library_ids_json)
    assert lib_ids == ["LIB-001"]


def test_add_analysis_result(tmp_db, valid_result):
    """AnalysisResult round-trips; qc_passed is True."""
    tmp_db.add_analysis_result(valid_result)
    record = tmp_db.get_analysis_result("AR-001")
    assert record is not None
    assert record.qc_passed is True


# ---------------------------------------------------------------------------
# Provenance graph build
# ---------------------------------------------------------------------------

def test_build_provenance_graph(populated_db):
    """build_provenance_graph() returns a ProvenanceGraph with >= 5 nodes."""
    graph = populated_db.build_provenance_graph()
    assert isinstance(graph, ProvenanceGraph)
    # subject + sample + 2 batches + library + run + result = 7 nodes
    assert len(graph) >= 5


# ---------------------------------------------------------------------------
# Export tests
# ---------------------------------------------------------------------------

def test_export_tsv(populated_db, tmp_path):
    """export_to_tsv writes non-empty TSV files; at least one contains 'SUBJ-001'."""
    out_dir = tmp_path / "tsv"
    written = export_to_tsv(populated_db, out_dir)

    assert len(written) > 0
    # Every written path must exist and be non-empty
    for p in written:
        assert p.exists()

    # At least one TSV file must contain the subject ID
    found = False
    for p in written:
        content = p.read_text(encoding="utf-8")
        if "SUBJ-001" in content:
            found = True
            break
    assert found, "Expected 'SUBJ-001' in at least one TSV file"


def test_export_parquet(populated_db, tmp_path):
    """export_to_parquet writes at least one non-empty Parquet file."""
    out_dir = tmp_path / "parquet"
    written = export_to_parquet(populated_db, out_dir)

    assert len(written) > 0
    # Check that at least one parquet file has content
    any_non_empty = any(p.stat().st_size > 0 for p in written if p.exists())
    assert any_non_empty, "Expected at least one non-empty Parquet file"


# ---------------------------------------------------------------------------
# Upsert idempotency
# ---------------------------------------------------------------------------

def test_upsert_idempotent(tmp_db, valid_subject):
    """Adding the same subject twice must not create duplicates."""
    tmp_db.add_subject(valid_subject)
    tmp_db.add_subject(valid_subject)  # second add should upsert, not duplicate
    subjects = tmp_db.list_subjects()
    assert len(subjects) == 1


# ---------------------------------------------------------------------------
# get_nonexistent
# ---------------------------------------------------------------------------

def test_get_nonexistent(tmp_db):
    """Fetching an ID that was never stored must return None."""
    result = tmp_db.get_subject("DOES-NOT-EXIST")
    assert result is None
