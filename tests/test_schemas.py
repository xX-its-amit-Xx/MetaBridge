"""Tests for MetaBridge Pydantic schemas."""
from __future__ import annotations

import pytest
from pydantic import ValidationError

from metabridge.schemas import (
    Subject, Sample, CultureBatch, Library, SequencingRun, AnalysisResult,
    BiologicalSex, HealthStatus, SampleType, StorageCondition,
    ContaminationFlag, LibraryType, SequencingPlatform,
)
from metabridge.schemas.culture_batch import CultureMedium
from metabridge.schemas.library import LibrarySource, LibraryStrategy
from metabridge.schemas.ontology import MIxSFields
from metabridge.schemas.sample import CollectionMethod


# ---------------------------------------------------------------------------
# Subject tests
# ---------------------------------------------------------------------------

def test_subject_valid(valid_subject):
    """Valid Subject round-trips correctly."""
    assert valid_subject.subject_id == "SUBJ-001"
    assert valid_subject.biological_sex == BiologicalSex.FEMALE


def test_subject_bad_date():
    """consent_date must be ISO 8601 (YYYY-MM-DD)."""
    with pytest.raises(ValidationError):
        Subject(
            subject_id="SUBJ-002",
            study_id="STUDY-001",
            consent_date="15/01/2024",
            anonymized=True,
            body_site="skin_forearm",
            created_by="tester",
        )


def test_subject_bad_body_site():
    """body_site must be in the allowed vocabulary."""
    with pytest.raises(ValidationError):
        Subject(
            subject_id="SUBJ-003",
            study_id="STUDY-001",
            consent_date="2024-01-01",
            anonymized=True,
            body_site="moon",
            created_by="tester",
        )


def test_subject_id_with_spaces():
    """subject_id must not contain spaces."""
    with pytest.raises(ValidationError):
        Subject(
            subject_id="SUBJ 001",
            study_id="STUDY-001",
            consent_date="2024-01-01",
            anonymized=True,
            body_site="skin_forearm",
            created_by="tester",
        )


def test_subject_age_out_of_range():
    """age_at_collection must be <= 130."""
    with pytest.raises(ValidationError):
        Subject(
            subject_id="SUBJ-004",
            study_id="STUDY-001",
            consent_date="2024-01-01",
            anonymized=True,
            age_at_collection=999,
            body_site="skin_forearm",
            created_by="tester",
        )


# ---------------------------------------------------------------------------
# Sample tests
# ---------------------------------------------------------------------------

def test_sample_valid(valid_sample):
    """Valid Sample stores the expected sample_id."""
    assert valid_sample.sample_id == "SAMP-001"


def test_sample_bad_date():
    """collection_date must be ISO 8601."""
    with pytest.raises(ValidationError):
        Sample(
            sample_id="SAMP-002",
            subject_id="SUBJ-001",
            collection_date="not-a-date",
            collection_method=CollectionMethod.SWAB,
            body_site="skin_forearm",
            sample_type=SampleType.METAGENOMIC_DNA,
            storage_condition=StorageCondition.MINUS_80C,
            created_by="tester",
        )


# ---------------------------------------------------------------------------
# CultureBatch tests
# ---------------------------------------------------------------------------

def _minimal_batch(**overrides) -> CultureBatch:
    """Return a minimal valid CultureBatch, with any fields overridden."""
    defaults = dict(
        batch_id="CB-MIN",
        sample_id="SAMP-001",
        organism_name="E. coli",
        culture_medium=CultureMedium.LB,
        incubation_temp_c=37.0,
        incubation_time_h=16.0,
        passage_number=0,
        culture_date="2024-03-01",
        contamination_flag=ContaminationFlag.CLEAN,
        created_by="tester",
    )
    defaults.update(overrides)
    return CultureBatch(**defaults)


def test_culture_batch_contaminated_requires_notes():
    """CONFIRMED contamination_flag without notes must raise ValidationError."""
    with pytest.raises(ValidationError):
        _minimal_batch(
            contamination_flag=ContaminationFlag.CONFIRMED,
            contamination_notes=None,
        )


def test_culture_batch_clean_no_notes_ok(valid_batch):
    """CLEAN batch with no contamination_notes is valid."""
    assert valid_batch.contamination_flag == ContaminationFlag.CLEAN
    assert valid_batch.contamination_notes is None


def test_culture_batch_custom_medium_requires_description():
    """CUSTOM medium without custom_medium_description must raise ValidationError."""
    with pytest.raises(ValidationError):
        _minimal_batch(
            culture_medium=CultureMedium.CUSTOM,
            custom_medium_description=None,
        )


# ---------------------------------------------------------------------------
# Library tests
# ---------------------------------------------------------------------------

def _minimal_library(**overrides) -> Library:
    """Return a minimal valid Library with sample_id set, any fields overridden."""
    defaults = dict(
        library_id="LIB-MIN",
        sample_id="SAMP-001",
        library_type=LibraryType.WGS,
        library_prep_kit="TruSeq",
        quantification_method="Qubit",
        prepared_date="2024-04-01",
        created_by="tester",
    )
    defaults.update(overrides)
    return Library(**defaults)


def test_library_no_parent():
    """Library with neither sample_id nor batch_id must raise ValueError."""
    with pytest.raises(ValueError):
        Library(
            library_id="LIB-NO-PARENT",
            sample_id=None,
            batch_id=None,
            library_type=LibraryType.WGS,
            library_prep_kit="TruSeq",
            quantification_method="Qubit",
            prepared_date="2024-04-01",
            created_by="tester",
        )


def test_library_valid_with_batch(valid_library):
    """Library linked to a batch_id is valid."""
    assert valid_library.library_id == "LIB-001"
    assert valid_library.batch_id == "CB-001"


def test_library_valid_with_sample():
    """Library linked only to a sample_id (no batch) is valid."""
    lib = Library(
        library_id="LIB-SAMPLE-ONLY",
        sample_id="SAMP-001",
        batch_id=None,
        library_type=LibraryType.METAGENOMICS_SHOTGUN,
        library_source=LibrarySource.METAGENOMIC,
        library_strategy=LibraryStrategy.WGS,
        library_prep_kit="Nextera XT",
        quantification_method="Qubit",
        prepared_date="2024-04-01",
        created_by="tester",
    )
    assert lib.sample_id == "SAMP-001"
    assert lib.batch_id is None


# ---------------------------------------------------------------------------
# SequencingRun tests
# ---------------------------------------------------------------------------

def test_sequencing_run_empty_libraries():
    """library_ids must have at least one entry."""
    with pytest.raises(ValidationError):
        SequencingRun(
            run_id="RUN-EMPTY",
            platform=SequencingPlatform.ILLUMINA,
            instrument_model="NovaSeq 6000",
            run_date="2024-02-05",
            library_ids=[],
            flowcell_id="H5WNKDSX5",
            created_by="tester",
        )


# ---------------------------------------------------------------------------
# AnalysisResult tests
# ---------------------------------------------------------------------------

def test_analysis_result_valid(valid_result):
    """Valid AnalysisResult stores qc_passed and summary_stats correctly."""
    assert valid_result.qc_passed is True
    assert valid_result.summary_stats is not None


# ---------------------------------------------------------------------------
# MIxSFields / ontology tests
# ---------------------------------------------------------------------------

def test_ontology_lat_lon_valid():
    """Well-formed lat/lon string passes validation."""
    m = MIxSFields(lat_lon="42.3601 -71.0589")
    assert m.lat_lon == "42.3601 -71.0589"


def test_ontology_lat_lon_invalid():
    """Non-numeric lat_lon string must raise ValidationError."""
    with pytest.raises(ValidationError):
        MIxSFields(lat_lon="not a coordinate")


def test_ontology_lat_lon_out_of_range():
    """Latitude > 90 must raise ValidationError."""
    with pytest.raises(ValidationError):
        MIxSFields(lat_lon="999.0 0.0")
