"""Sample schema — a physical sample derived from a Subject."""

from __future__ import annotations

import re
from enum import Enum
from typing import Optional

from pydantic import Field, field_validator

from metabridge.schemas.base import AuditMixin
from metabridge.schemas.ontology import MIxSFields


class SampleType(str, Enum):
    """Physical form / molecular type of the sample.

    Distinguishing DNA from whole cells matters because downstream
    processing (extraction kits, QC assays) differs.
    """

    WHOLE_CELLS = "whole_cells"
    GENOMIC_DNA = "genomic_dna"
    TOTAL_RNA = "total_rna"
    MRNA = "mrna"
    METAGENOMIC_DNA = "metagenomic_dna"
    AMPLICON = "amplicon"
    CFNA = "cell_free_dna"
    OTHER = "other"


class CollectionMethod(str, Enum):
    """Technique used to physically obtain the sample from the subject."""

    SWAB = "swab"
    BIOPSY = "biopsy"
    BLOOD_DRAW = "blood_draw"
    SALIVA_COLLECTION = "saliva_collection"
    URINE_MIDSTREAM = "urine_midstream"
    STOOL_COLLECTION = "stool_collection"
    BRONCHOALVEOLAR_LAVAGE = "bronchoalveolar_lavage"
    OTHER = "other"


class StorageCondition(str, Enum):
    """Storage condition between collection and downstream processing.

    Temperature matters enormously for nucleic-acid integrity — recording it
    at ingest time is cheaper than discovering RNA degradation post-hoc.
    """

    MINUS_80C = "-80C"
    MINUS_20C = "-20C"
    MINUS_196C_LN2 = "-196C_LN2"
    FOUR_C = "4C"
    ROOM_TEMP = "room_temperature"
    IMMEDIATE_EXTRACTION = "immediate_extraction"
    UNKNOWN = "unknown"


class Sample(AuditMixin):
    """A physical specimen derived from a Subject.

    Links back to the donor via subject_id and carries all the metadata
    needed to interpret downstream assay results in context.
    """

    sample_id: str = Field(
        description="Unique sample identifier, typically lab-assigned."
    )
    subject_id: str = Field(
        description="Identifier of the Subject this sample was collected from."
    )
    collection_date: str = Field(
        description="ISO 8601 date of sample collection (YYYY-MM-DD)."
    )
    collection_method: CollectionMethod = Field(
        description="Physical technique used to obtain this sample."
    )
    body_site: str = Field(
        description="Specific body site sampled (must match Subject.body_site)."
    )
    sample_type: SampleType = Field(
        description="Molecular or physical form of the sample."
    )
    storage_condition: StorageCondition = Field(
        default=StorageCondition.UNKNOWN,
        description="How the sample was stored between collection and processing.",
    )
    volume_ul: Optional[float] = Field(
        default=None,
        gt=0,
        description="Sample volume in microlitres.",
    )
    concentration_ng_ul: Optional[float] = Field(
        default=None,
        ge=0,
        description="Nucleic acid concentration (ng/µL) from a quantification assay.",
    )
    rin_score: Optional[float] = Field(
        default=None,
        ge=1.0,
        le=10.0,
        description="RNA integrity number (1–10). Only relevant for RNA samples.",
    )
    dna_quality_260_280: Optional[float] = Field(
        default=None,
        description="260/280 absorbance ratio from NanoDrop. ~1.8 is good for DNA.",
    )
    mixs: Optional[MIxSFields] = Field(
        default=None,
        description="Optional ENA/MIxS metadata for this sample.",
    )

    @field_validator("collection_date")
    @classmethod
    def validate_iso_date(cls, v: str) -> str:
        if not re.match(r"^\d{4}-\d{2}-\d{2}$", v):
            raise ValueError(f"collection_date must be YYYY-MM-DD, got: {v!r}")
        return v

    @field_validator("sample_id", "subject_id")
    @classmethod
    def no_whitespace(cls, v: str) -> str:
        if " " in v:
            raise ValueError(f"IDs must not contain spaces, got: {v!r}")
        return v
