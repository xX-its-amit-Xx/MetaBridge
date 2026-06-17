"""Shared pytest fixtures for MetaBridge."""
from __future__ import annotations

import csv
import datetime
import os
import tempfile
from pathlib import Path

import pytest

from metabridge.schemas import (
    Subject, Sample, CultureBatch, Library, SequencingRun, AnalysisResult,
    BiologicalSex, HealthStatus, SampleType, StorageCondition,
    ContaminationFlag, LibraryType, SequencingPlatform,
)
from metabridge.schemas.culture_batch import CultureMedium
from metabridge.schemas.library import LibrarySource, LibraryStrategy
from metabridge.schemas.sample import CollectionMethod


@pytest.fixture
def valid_subject() -> Subject:
    return Subject(
        subject_id="SUBJ-001",
        study_id="SKIN-MICROBIOME-2024",
        consent_date="2024-01-15",
        anonymized=True,
        age_at_collection=34,
        biological_sex=BiologicalSex.FEMALE,
        body_site="skin_forearm",
        health_status=HealthStatus.HEALTHY,
        created_by="test_user",
    )


@pytest.fixture
def valid_sample() -> Sample:
    return Sample(
        sample_id="SAMP-001",
        subject_id="SUBJ-001",
        collection_date="2024-01-20",
        collection_method=CollectionMethod.SWAB,
        body_site="skin_forearm",
        sample_type=SampleType.METAGENOMIC_DNA,
        storage_condition=StorageCondition.MINUS_80C,
        created_by="test_user",
    )


@pytest.fixture
def valid_batch() -> CultureBatch:
    return CultureBatch(
        batch_id="CB-001",
        sample_id="SAMP-001",
        organism_name="Staphylococcus epidermidis",
        ncbi_taxon_id=1282,
        culture_medium=CultureMedium.TSB,
        incubation_temp_c=37.0,
        incubation_time_h=18.0,
        passage_number=0,
        culture_date="2024-01-25",
        contamination_flag=ContaminationFlag.CLEAN,
        created_by="test_user",
    )


@pytest.fixture
def contaminated_batch() -> CultureBatch:
    return CultureBatch(
        batch_id="CB-CONTAM-001",
        sample_id="SAMP-001",
        organism_name="Staphylococcus epidermidis",
        ncbi_taxon_id=1282,
        culture_medium=CultureMedium.TSB,
        incubation_temp_c=37.0,
        incubation_time_h=18.0,
        passage_number=0,
        culture_date="2024-01-25",
        contamination_flag=ContaminationFlag.CONFIRMED,
        contamination_notes="16S rRNA confirms Bacillus subtilis contamination.",
        created_by="test_user",
    )


@pytest.fixture
def valid_library() -> Library:
    return Library(
        library_id="LIB-001",
        batch_id="CB-001",
        library_type=LibraryType.METAGENOMICS_SHOTGUN,
        library_source=LibrarySource.METAGENOMIC,
        library_strategy=LibraryStrategy.WGS,
        library_prep_kit="Nextera XT",
        insert_size_bp=350,
        barcode_sequence="ATCACG+CGATGT",
        quantification_method="Qubit",
        concentration_nm=4.2,
        prepared_date="2024-02-01",
        created_by="test_user",
    )


@pytest.fixture
def valid_run() -> SequencingRun:
    return SequencingRun(
        run_id="RUN-001",
        platform=SequencingPlatform.ILLUMINA,
        instrument_model="NovaSeq 6000",
        run_date="2024-02-05",
        library_ids=["LIB-001"],
        flowcell_id="H5WNKDSX5",
        read_length="2x150bp",
        total_reads=50000000,
        q30_percent=94.2,
        created_by="test_user",
    )


@pytest.fixture
def valid_result() -> AnalysisResult:
    return AnalysisResult(
        result_id="AR-001",
        run_id="RUN-001",
        pipeline_name="nf-core/ampliseq",
        pipeline_version="2.7.0",
        analysis_date="2024-02-10",
        output_path="/data/results/AR-001",
        qc_passed=True,
        summary_stats={"mapped_reads_pct": 97.3, "species_richness": 142},
        created_by="test_user",
    )


@pytest.fixture
def tmp_db(tmp_path):
    from metabridge.storage.database import MetaBridgeDB
    return MetaBridgeDB(str(tmp_path / "test.db"))


@pytest.fixture
def populated_db(tmp_db, valid_subject, valid_sample, valid_batch,
                  contaminated_batch, valid_library, valid_run, valid_result):
    tmp_db.add_subject(valid_subject)
    tmp_db.add_sample(valid_sample)
    tmp_db.add_culture_batch(valid_batch)
    tmp_db.add_culture_batch(contaminated_batch)
    tmp_db.add_library(valid_library)
    tmp_db.add_sequencing_run(valid_run)
    tmp_db.add_analysis_result(valid_result)
    return tmp_db


@pytest.fixture
def bad_subject_csv(tmp_path) -> Path:
    p = tmp_path / "bad_subjects.csv"
    rows = [
        # valid
        {"subject_id": "SUBJ-GOOD-001", "study_id": "TEST-001", "consent_date": "2024-01-01",
         "anonymized": "true", "age_at_collection": "30", "biological_sex": "female",
         "body_site": "skin_forearm", "health_status": "healthy", "created_by": "tester"},
        # missing subject_id
        {"subject_id": "", "study_id": "TEST-001", "consent_date": "2024-01-01",
         "anonymized": "true", "age_at_collection": "25", "biological_sex": "male",
         "body_site": "skin_forearm", "health_status": "healthy", "created_by": "tester"},
        # bad date format
        {"subject_id": "SUBJ-GOOD-003", "study_id": "TEST-001", "consent_date": "15/01/2024",
         "anonymized": "true", "age_at_collection": "40", "biological_sex": "female",
         "body_site": "skin_forearm", "health_status": "healthy", "created_by": "tester"},
        # invalid body_site
        {"subject_id": "SUBJ-GOOD-004", "study_id": "TEST-001", "consent_date": "2024-01-01",
         "anonymized": "true", "age_at_collection": "28", "biological_sex": "male",
         "body_site": "forehead_left", "health_status": "healthy", "created_by": "tester"},
        # age out of range
        {"subject_id": "SUBJ-GOOD-005", "study_id": "TEST-001", "consent_date": "2024-01-01",
         "anonymized": "true", "age_at_collection": "999", "biological_sex": "female",
         "body_site": "skin_forearm", "health_status": "healthy", "created_by": "tester"},
    ]
    fieldnames = list(rows[0].keys())
    with open(p, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)
    return p


@pytest.fixture
def good_subject_csv(tmp_path) -> Path:
    p = tmp_path / "good_subjects.csv"
    rows = [
        {"subject_id": "SUBJ-A001", "study_id": "TEST-001", "consent_date": "2024-01-01",
         "anonymized": "true", "age_at_collection": "30", "biological_sex": "female",
         "body_site": "skin_forearm", "health_status": "healthy", "created_by": "tester"},
        {"subject_id": "SUBJ-A002", "study_id": "TEST-001", "consent_date": "2024-02-15",
         "anonymized": "true", "age_at_collection": "45", "biological_sex": "male",
         "body_site": "skin_retroauricular_crease", "health_status": "diseased", "created_by": "tester"},
        {"subject_id": "SUBJ-A003", "study_id": "TEST-001", "consent_date": "2024-03-10",
         "anonymized": "true", "age_at_collection": "62", "biological_sex": "female",
         "body_site": "skin_forearm", "health_status": "healthy", "created_by": "tester"},
    ]
    fieldnames = list(rows[0].keys())
    with open(p, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)
    return p
