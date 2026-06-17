"""SequencingRun schema — a single instrument run containing one or more Libraries."""

from __future__ import annotations

import re
from enum import Enum
from typing import Optional

from pydantic import Field, field_validator

from metabridge.schemas.base import AuditMixin


class SequencingPlatform(str, Enum):
    """Sequencing instrument family.

    Kept at the platform level (not model level) to avoid constant schema
    updates as new instruments are released.
    """

    ILLUMINA = "illumina"
    NANOPORE = "nanopore"
    PACBIO = "pacbio"
    ELEMENT_BIOSCIENCES = "element_biosciences"
    MGI = "mgi"
    OTHER = "other"


class SequencingRun(AuditMixin):
    """A single sequencing instrument run.

    One run typically contains many libraries (multiplexed via barcodes).
    The library_ids list links this run back to all Library records it
    processed.
    """

    run_id: str = Field(
        description="Unique run identifier, typically assigned by the instrument or facility."
    )
    platform: SequencingPlatform = Field(
        description="Sequencing instrument platform."
    )
    instrument_model: str = Field(
        description="Specific instrument model, e.g. 'NovaSeq 6000', 'MinION', 'Sequel IIe'."
    )
    run_date: str = Field(
        description="ISO 8601 date the run was initiated (YYYY-MM-DD)."
    )
    library_ids: list[str] = Field(
        min_length=1,
        description="List of Library IDs included in this run.",
    )
    flowcell_id: str = Field(
        description="Instrument flowcell or flow-cell barcode."
    )
    read_length: Optional[str] = Field(
        default=None,
        description="Read length configuration, e.g. '2x150bp', '1x75bp', 'variable'.",
    )
    total_reads: Optional[int] = Field(
        default=None,
        ge=0,
        description="Total number of reads (or read pairs) produced by the run.",
    )
    q30_percent: Optional[float] = Field(
        default=None,
        ge=0.0,
        le=100.0,
        description="Percentage of bases with Phred quality ≥ 30.",
    )
    run_folder: Optional[str] = Field(
        default=None,
        description="Path to the instrument output folder (local or remote URI).",
    )
    samplesheet_path: Optional[str] = Field(
        default=None,
        description="Path to the Illumina SampleSheet.csv used for demultiplexing.",
    )

    @field_validator("run_date")
    @classmethod
    def validate_iso_date(cls, v: str) -> str:
        if not re.match(r"^\d{4}-\d{2}-\d{2}$", v):
            raise ValueError(f"run_date must be YYYY-MM-DD, got: {v!r}")
        return v

    @field_validator("run_id", "flowcell_id")
    @classmethod
    def no_whitespace(cls, v: str) -> str:
        if " " in v:
            raise ValueError(f"IDs must not contain spaces, got: {v!r}")
        return v
