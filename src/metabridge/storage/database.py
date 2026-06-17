"""SQLite backend for MetaBridge using SQLModel."""
from __future__ import annotations

import datetime
import json
from pathlib import Path
from typing import Any, Optional

from sqlalchemy import Column, String
from sqlmodel import Field, Session, SQLModel, create_engine, select

from metabridge.schemas import (
    Subject, Sample, CultureBatch, Library, SequencingRun, AnalysisResult,
)
from metabridge.provenance.graph import ProvenanceGraph, ProvenanceNode


# ---------------------------------------------------------------------------
# SQLModel table classes
# ---------------------------------------------------------------------------

class SubjectRecord(SQLModel, table=True):
    """Persisted representation of a Subject Pydantic model."""

    __tablename__ = "subjects"

    id: Optional[int] = Field(default=None, primary_key=True)
    subject_id: str = Field(index=True, unique=True)
    study_id: str
    consent_date: str
    anonymized: bool
    age_at_collection: Optional[int] = None
    biological_sex: str
    ethnicity: Optional[str] = None
    body_site: str
    health_status: str
    created_by: str
    created_at: datetime.datetime = Field(default_factory=datetime.datetime.utcnow)
    updated_by: Optional[str] = None
    updated_at: Optional[datetime.datetime] = None
    notes: Optional[str] = None


class SampleRecord(SQLModel, table=True):
    """Persisted representation of a Sample Pydantic model."""

    __tablename__ = "samples"

    id: Optional[int] = Field(default=None, primary_key=True)
    sample_id: str = Field(index=True, unique=True)
    subject_id: str = Field(index=True)
    collection_date: str
    collection_method: str
    body_site: str
    sample_type: str
    storage_condition: str
    volume_ul: Optional[float] = None
    concentration_ng_ul: Optional[float] = None
    rin_score: Optional[float] = None
    dna_quality_260_280: Optional[float] = None
    created_by: str
    created_at: datetime.datetime = Field(default_factory=datetime.datetime.utcnow)
    updated_by: Optional[str] = None
    updated_at: Optional[datetime.datetime] = None
    notes: Optional[str] = None


class CultureBatchRecord(SQLModel, table=True):
    """Persisted representation of a CultureBatch Pydantic model."""

    __tablename__ = "culture_batches"

    id: Optional[int] = Field(default=None, primary_key=True)
    batch_id: str = Field(index=True, unique=True)
    sample_id: str = Field(index=True)
    organism_name: str
    ncbi_taxon_id: Optional[int] = None
    culture_medium: str
    custom_medium_description: Optional[str] = None
    incubation_temp_c: float
    incubation_time_h: float
    passage_number: int
    culture_date: str
    contamination_flag: str
    contamination_notes: Optional[str] = None
    created_by: str
    created_at: datetime.datetime = Field(default_factory=datetime.datetime.utcnow)
    updated_by: Optional[str] = None
    updated_at: Optional[datetime.datetime] = None
    notes: Optional[str] = None


class LibraryRecord(SQLModel, table=True):
    """Persisted representation of a Library Pydantic model."""

    __tablename__ = "libraries"

    id: Optional[int] = Field(default=None, primary_key=True)
    library_id: str = Field(index=True, unique=True)
    sample_id: Optional[str] = None
    batch_id: Optional[str] = None
    library_type: str
    library_source: str
    library_strategy: str
    library_prep_kit: str
    insert_size_bp: Optional[int] = None
    barcode_sequence: Optional[str] = None
    quantification_method: str
    concentration_nm: Optional[float] = None
    prepared_date: str
    created_by: str
    created_at: datetime.datetime = Field(default_factory=datetime.datetime.utcnow)
    updated_by: Optional[str] = None
    updated_at: Optional[datetime.datetime] = None
    notes: Optional[str] = None


class SequencingRunRecord(SQLModel, table=True):
    """Persisted representation of a SequencingRun Pydantic model."""

    __tablename__ = "sequencing_runs"

    id: Optional[int] = Field(default=None, primary_key=True)
    run_id: str = Field(index=True, unique=True)
    platform: str
    instrument_model: str
    run_date: str
    library_ids_json: str  # JSON-serialized list[str]
    flowcell_id: str
    read_length: Optional[str] = None
    total_reads: Optional[int] = None
    q30_percent: Optional[float] = None
    run_folder: Optional[str] = None
    samplesheet_path: Optional[str] = None
    created_by: str
    created_at: datetime.datetime = Field(default_factory=datetime.datetime.utcnow)
    updated_by: Optional[str] = None
    updated_at: Optional[datetime.datetime] = None
    notes: Optional[str] = None


class AnalysisResultRecord(SQLModel, table=True):
    """Persisted representation of an AnalysisResult Pydantic model."""

    __tablename__ = "analysis_results"

    id: Optional[int] = Field(default=None, primary_key=True)
    result_id: str = Field(index=True, unique=True)
    run_id: str = Field(index=True)
    pipeline_name: str
    pipeline_version: str
    analysis_date: str
    output_path: str
    qc_passed: bool
    summary_stats_json: Optional[str] = None  # JSON-serialized dict
    created_by: str
    created_at: datetime.datetime = Field(default_factory=datetime.datetime.utcnow)
    updated_by: Optional[str] = None
    updated_at: Optional[datetime.datetime] = None
    notes: Optional[str] = None


# ---------------------------------------------------------------------------
# Standalone init helper
# ---------------------------------------------------------------------------

def init_db(db_path: str = "metabridge.db") -> None:
    """Create all SQLModel tables in the given SQLite file.

    Intended for use as a standalone setup step (e.g., CLI ``metabridge init``).
    For programmatic use, prefer :class:`MetaBridgeDB` which creates tables
    automatically on construction.
    """
    engine = create_engine(f"sqlite:///{db_path}", echo=False)
    SQLModel.metadata.create_all(engine)


# ---------------------------------------------------------------------------
# High-level database interface
# ---------------------------------------------------------------------------

class MetaBridgeDB:
    """High-level interface to the MetaBridge SQLite database."""

    def __init__(self, db_path: str = "metabridge.db") -> None:
        self.db_path = db_path
        self.engine = create_engine(f"sqlite:///{db_path}", echo=False)
        SQLModel.metadata.create_all(self.engine)

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _coerce_enums(data: dict[str, Any]) -> dict[str, Any]:
        """Convert any Enum values in *data* to their .value strings in-place.

        Uses mode='python' dump so datetime objects remain as datetime instances
        (required by SQLAlchemy's SQLite DateTime column).  Only the top-level
        values are coerced; nested dicts/lists are left as-is because they are
        stored as JSON blobs anyway.
        """
        from enum import Enum as _Enum
        return {k: (v.value if isinstance(v, _Enum) else v) for k, v in data.items()}

    def _subject_data(self, subject: Subject) -> dict[str, Any]:
        """Flatten a Subject Pydantic model to a plain dict suitable for SubjectRecord."""
        # mode='python' keeps datetime objects intact so SQLAlchemy is happy.
        raw = subject.model_dump(mode="python")
        return self._coerce_enums(raw)

    def _sample_data(self, sample: Sample) -> dict[str, Any]:
        data = sample.model_dump(mode="python")
        # Drop nested MIxS field — not stored in the flat table
        data.pop("mixs", None)
        return self._coerce_enums(data)

    def _culture_batch_data(self, batch: CultureBatch) -> dict[str, Any]:
        return self._coerce_enums(batch.model_dump(mode="python"))

    def _library_data(self, lib: Library) -> dict[str, Any]:
        return self._coerce_enums(lib.model_dump(mode="python"))

    def _sequencing_run_data(self, run: SequencingRun) -> dict[str, Any]:
        data = run.model_dump(mode="python")
        library_ids = data.pop("library_ids", [])
        data["library_ids_json"] = json.dumps(library_ids)
        return self._coerce_enums(data)

    def _analysis_result_data(self, result: AnalysisResult) -> dict[str, Any]:
        data = result.model_dump(mode="python")
        summary_stats = data.pop("summary_stats", None)
        data["summary_stats_json"] = json.dumps(summary_stats) if summary_stats is not None else None
        return self._coerce_enums(data)

    # ------------------------------------------------------------------
    # Add / upsert methods
    # ------------------------------------------------------------------

    def add_subject(self, subject: Subject) -> SubjectRecord:
        """Insert or update a Subject record.  Returns the persisted record."""
        data = self._subject_data(subject)
        with Session(self.engine) as session:
            existing = session.exec(
                select(SubjectRecord).where(SubjectRecord.subject_id == subject.subject_id)
            ).first()
            if existing:
                for k, v in data.items():
                    setattr(existing, k, v)
                session.add(existing)
                session.commit()
                session.refresh(existing)
                return existing
            else:
                record = SubjectRecord(**data)
                session.add(record)
                session.commit()
                session.refresh(record)
                return record

    def add_sample(self, sample: Sample) -> SampleRecord:
        """Insert or update a Sample record.  Returns the persisted record."""
        data = self._sample_data(sample)
        with Session(self.engine) as session:
            existing = session.exec(
                select(SampleRecord).where(SampleRecord.sample_id == sample.sample_id)
            ).first()
            if existing:
                for k, v in data.items():
                    setattr(existing, k, v)
                session.add(existing)
                session.commit()
                session.refresh(existing)
                return existing
            else:
                record = SampleRecord(**data)
                session.add(record)
                session.commit()
                session.refresh(record)
                return record

    def add_culture_batch(self, batch: CultureBatch) -> CultureBatchRecord:
        """Insert or update a CultureBatch record.  Returns the persisted record."""
        data = self._culture_batch_data(batch)
        with Session(self.engine) as session:
            existing = session.exec(
                select(CultureBatchRecord).where(CultureBatchRecord.batch_id == batch.batch_id)
            ).first()
            if existing:
                for k, v in data.items():
                    setattr(existing, k, v)
                session.add(existing)
                session.commit()
                session.refresh(existing)
                return existing
            else:
                record = CultureBatchRecord(**data)
                session.add(record)
                session.commit()
                session.refresh(record)
                return record

    def add_library(self, lib: Library) -> LibraryRecord:
        """Insert or update a Library record.  Returns the persisted record."""
        data = self._library_data(lib)
        with Session(self.engine) as session:
            existing = session.exec(
                select(LibraryRecord).where(LibraryRecord.library_id == lib.library_id)
            ).first()
            if existing:
                for k, v in data.items():
                    setattr(existing, k, v)
                session.add(existing)
                session.commit()
                session.refresh(existing)
                return existing
            else:
                record = LibraryRecord(**data)
                session.add(record)
                session.commit()
                session.refresh(record)
                return record

    def add_sequencing_run(self, run: SequencingRun) -> SequencingRunRecord:
        """Insert or update a SequencingRun record.  Returns the persisted record.

        ``run.library_ids`` is serialised to a JSON string stored in
        ``library_ids_json``.
        """
        data = self._sequencing_run_data(run)
        with Session(self.engine) as session:
            existing = session.exec(
                select(SequencingRunRecord).where(SequencingRunRecord.run_id == run.run_id)
            ).first()
            if existing:
                for k, v in data.items():
                    setattr(existing, k, v)
                session.add(existing)
                session.commit()
                session.refresh(existing)
                return existing
            else:
                record = SequencingRunRecord(**data)
                session.add(record)
                session.commit()
                session.refresh(record)
                return record

    def add_analysis_result(self, result: AnalysisResult) -> AnalysisResultRecord:
        """Insert or update an AnalysisResult record.  Returns the persisted record.

        ``result.summary_stats`` is serialised to a JSON string stored in
        ``summary_stats_json``.
        """
        data = self._analysis_result_data(result)
        with Session(self.engine) as session:
            existing = session.exec(
                select(AnalysisResultRecord).where(
                    AnalysisResultRecord.result_id == result.result_id
                )
            ).first()
            if existing:
                for k, v in data.items():
                    setattr(existing, k, v)
                session.add(existing)
                session.commit()
                session.refresh(existing)
                return existing
            else:
                record = AnalysisResultRecord(**data)
                session.add(record)
                session.commit()
                session.refresh(record)
                return record

    # ------------------------------------------------------------------
    # Getter methods
    # ------------------------------------------------------------------

    def get_subject(self, subject_id: str) -> Optional[SubjectRecord]:
        """Return the SubjectRecord with the given subject_id, or None."""
        with Session(self.engine) as session:
            return session.exec(
                select(SubjectRecord).where(SubjectRecord.subject_id == subject_id)
            ).first()

    def get_sample(self, sample_id: str) -> Optional[SampleRecord]:
        """Return the SampleRecord with the given sample_id, or None."""
        with Session(self.engine) as session:
            return session.exec(
                select(SampleRecord).where(SampleRecord.sample_id == sample_id)
            ).first()

    def get_culture_batch(self, batch_id: str) -> Optional[CultureBatchRecord]:
        """Return the CultureBatchRecord with the given batch_id, or None."""
        with Session(self.engine) as session:
            return session.exec(
                select(CultureBatchRecord).where(CultureBatchRecord.batch_id == batch_id)
            ).first()

    def get_library(self, library_id: str) -> Optional[LibraryRecord]:
        """Return the LibraryRecord with the given library_id, or None."""
        with Session(self.engine) as session:
            return session.exec(
                select(LibraryRecord).where(LibraryRecord.library_id == library_id)
            ).first()

    def get_sequencing_run(self, run_id: str) -> Optional[SequencingRunRecord]:
        """Return the SequencingRunRecord with the given run_id, or None."""
        with Session(self.engine) as session:
            return session.exec(
                select(SequencingRunRecord).where(SequencingRunRecord.run_id == run_id)
            ).first()

    def get_analysis_result(self, result_id: str) -> Optional[AnalysisResultRecord]:
        """Return the AnalysisResultRecord with the given result_id, or None."""
        with Session(self.engine) as session:
            return session.exec(
                select(AnalysisResultRecord).where(
                    AnalysisResultRecord.result_id == result_id
                )
            ).first()

    # ------------------------------------------------------------------
    # List methods
    # ------------------------------------------------------------------

    def list_subjects(self) -> list[SubjectRecord]:
        """Return all SubjectRecords."""
        with Session(self.engine) as session:
            return list(session.exec(select(SubjectRecord)).all())

    def list_samples(self, subject_id: str | None = None) -> list[SampleRecord]:
        """Return all SampleRecords, optionally filtered by subject_id."""
        with Session(self.engine) as session:
            query = select(SampleRecord)
            if subject_id is not None:
                query = query.where(SampleRecord.subject_id == subject_id)
            return list(session.exec(query).all())

    def list_culture_batches(self, sample_id: str | None = None) -> list[CultureBatchRecord]:
        """Return all CultureBatchRecords, optionally filtered by sample_id."""
        with Session(self.engine) as session:
            query = select(CultureBatchRecord)
            if sample_id is not None:
                query = query.where(CultureBatchRecord.sample_id == sample_id)
            return list(session.exec(query).all())

    def list_libraries(self) -> list[LibraryRecord]:
        """Return all LibraryRecords."""
        with Session(self.engine) as session:
            return list(session.exec(select(LibraryRecord)).all())

    def list_sequencing_runs(self) -> list[SequencingRunRecord]:
        """Return all SequencingRunRecords."""
        with Session(self.engine) as session:
            return list(session.exec(select(SequencingRunRecord)).all())

    def list_analysis_results(self) -> list[AnalysisResultRecord]:
        """Return all AnalysisResultRecords."""
        with Session(self.engine) as session:
            return list(session.exec(select(AnalysisResultRecord)).all())

    # ------------------------------------------------------------------
    # Provenance graph
    # ------------------------------------------------------------------

    def build_provenance_graph(self) -> ProvenanceGraph:
        """Build and return a full :class:`ProvenanceGraph` from all DB records.

        The graph follows the chain:
        Subject -> Sample -> CultureBatch -> Library -> SequencingRun -> AnalysisResult

        A Library may link to either a Sample or a CultureBatch (or both).
        """
        graph = ProvenanceGraph()

        # ---- Subjects -------------------------------------------------------
        for subj in self.list_subjects():
            attrs = {
                k: v
                for k, v in {
                    "subject_id": subj.subject_id,
                    "study_id": subj.study_id,
                    "consent_date": subj.consent_date,
                    "anonymized": subj.anonymized,
                    "age_at_collection": subj.age_at_collection,
                    "biological_sex": subj.biological_sex,
                    "ethnicity": subj.ethnicity,
                    "body_site": subj.body_site,
                    "health_status": subj.health_status,
                    "notes": subj.notes,
                }.items()
                if v is not None
            }
            graph.add_node(
                ProvenanceNode(
                    node_id=subj.subject_id,
                    entity_type="Subject",
                    attributes=attrs,
                    created_by=subj.created_by,
                    created_at=subj.created_at,
                )
            )

        # ---- Samples --------------------------------------------------------
        for samp in self.list_samples():
            attrs = {
                k: v
                for k, v in {
                    "sample_id": samp.sample_id,
                    "subject_id": samp.subject_id,
                    "collection_date": samp.collection_date,
                    "collection_method": samp.collection_method,
                    "body_site": samp.body_site,
                    "sample_type": samp.sample_type,
                    "storage_condition": samp.storage_condition,
                    "volume_ul": samp.volume_ul,
                    "concentration_ng_ul": samp.concentration_ng_ul,
                    "rin_score": samp.rin_score,
                    "dna_quality_260_280": samp.dna_quality_260_280,
                    "notes": samp.notes,
                }.items()
                if v is not None
            }
            graph.add_node(
                ProvenanceNode(
                    node_id=samp.sample_id,
                    entity_type="Sample",
                    attributes=attrs,
                    created_by=samp.created_by,
                    created_at=samp.created_at,
                )
            )

        # ---- CultureBatches -------------------------------------------------
        for batch in self.list_culture_batches():
            attrs = {
                k: v
                for k, v in {
                    "batch_id": batch.batch_id,
                    "sample_id": batch.sample_id,
                    "organism_name": batch.organism_name,
                    "ncbi_taxon_id": batch.ncbi_taxon_id,
                    "culture_medium": batch.culture_medium,
                    "custom_medium_description": batch.custom_medium_description,
                    "incubation_temp_c": batch.incubation_temp_c,
                    "incubation_time_h": batch.incubation_time_h,
                    "passage_number": batch.passage_number,
                    "culture_date": batch.culture_date,
                    "contamination_flag": batch.contamination_flag,
                    "contamination_notes": batch.contamination_notes,
                    "notes": batch.notes,
                }.items()
                if v is not None
            }
            graph.add_node(
                ProvenanceNode(
                    node_id=batch.batch_id,
                    entity_type="CultureBatch",
                    attributes=attrs,
                    created_by=batch.created_by,
                    created_at=batch.created_at,
                )
            )

        # ---- Libraries ------------------------------------------------------
        for lib in self.list_libraries():
            attrs = {
                k: v
                for k, v in {
                    "library_id": lib.library_id,
                    "sample_id": lib.sample_id,
                    "batch_id": lib.batch_id,
                    "library_type": lib.library_type,
                    "library_source": lib.library_source,
                    "library_strategy": lib.library_strategy,
                    "library_prep_kit": lib.library_prep_kit,
                    "insert_size_bp": lib.insert_size_bp,
                    "barcode_sequence": lib.barcode_sequence,
                    "quantification_method": lib.quantification_method,
                    "concentration_nm": lib.concentration_nm,
                    "prepared_date": lib.prepared_date,
                    "notes": lib.notes,
                }.items()
                if v is not None
            }
            graph.add_node(
                ProvenanceNode(
                    node_id=lib.library_id,
                    entity_type="Library",
                    attributes=attrs,
                    created_by=lib.created_by,
                    created_at=lib.created_at,
                )
            )

        # ---- SequencingRuns -------------------------------------------------
        for run in self.list_sequencing_runs():
            attrs = {
                k: v
                for k, v in {
                    "run_id": run.run_id,
                    "platform": run.platform,
                    "instrument_model": run.instrument_model,
                    "run_date": run.run_date,
                    "flowcell_id": run.flowcell_id,
                    "read_length": run.read_length,
                    "total_reads": run.total_reads,
                    "q30_percent": run.q30_percent,
                    "run_folder": run.run_folder,
                    "samplesheet_path": run.samplesheet_path,
                    "notes": run.notes,
                }.items()
                if v is not None
            }
            graph.add_node(
                ProvenanceNode(
                    node_id=run.run_id,
                    entity_type="SequencingRun",
                    attributes=attrs,
                    created_by=run.created_by,
                    created_at=run.created_at,
                )
            )

        # ---- AnalysisResults ------------------------------------------------
        for result in self.list_analysis_results():
            attrs = {
                k: v
                for k, v in {
                    "result_id": result.result_id,
                    "run_id": result.run_id,
                    "pipeline_name": result.pipeline_name,
                    "pipeline_version": result.pipeline_version,
                    "analysis_date": result.analysis_date,
                    "output_path": result.output_path,
                    "qc_passed": result.qc_passed,
                    "notes": result.notes,
                }.items()
                if v is not None
            }
            graph.add_node(
                ProvenanceNode(
                    node_id=result.result_id,
                    entity_type="AnalysisResult",
                    attributes=attrs,
                    created_by=result.created_by,
                    created_at=result.created_at,
                )
            )

        # ---- Edges ----------------------------------------------------------

        # Sample -> derived from Subject
        for samp in self.list_samples():
            if samp.subject_id in graph and samp.sample_id in graph:
                graph.add_edge(samp.subject_id, samp.sample_id)

        # CultureBatch -> derived from Sample
        for batch in self.list_culture_batches():
            if batch.sample_id in graph and batch.batch_id in graph:
                graph.add_edge(batch.sample_id, batch.batch_id)

        # Library -> derived from CultureBatch and/or Sample
        for lib in self.list_libraries():
            if lib.batch_id and lib.batch_id in graph and lib.library_id in graph:
                graph.add_edge(lib.batch_id, lib.library_id)
            if lib.sample_id and lib.sample_id in graph and lib.library_id in graph:
                graph.add_edge(lib.sample_id, lib.library_id)

        # SequencingRun -> derived from Libraries
        for run in self.list_sequencing_runs():
            library_ids: list[str] = json.loads(run.library_ids_json)
            for lib_id in library_ids:
                if lib_id in graph and run.run_id in graph:
                    graph.add_edge(lib_id, run.run_id)

        # AnalysisResult -> derived from SequencingRun
        for result in self.list_analysis_results():
            if result.run_id in graph and result.result_id in graph:
                graph.add_edge(result.run_id, result.result_id)

        return graph
