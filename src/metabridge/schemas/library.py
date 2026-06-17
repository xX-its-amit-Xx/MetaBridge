"""Library schema — a sequencing library prepared from a Sample or CultureBatch."""

from __future__ import annotations

import re
from enum import Enum
from typing import Optional

from pydantic import Field, field_validator

from metabridge.schemas.base import AuditMixin


class LibraryType(str, Enum):
    """Sequencing assay type.

    Drives downstream analysis pipeline selection — a metagenomics library
    goes to assembly, a 16S amplicon library to OTU/ASV calling.
    """

    WGS = "wgs"
    METAGENOMICS_SHOTGUN = "metagenomics_shotgun"
    AMPLICON_16S = "amplicon_16s"
    AMPLICON_ITS = "amplicon_its"
    RNASEQ = "rnaseq"
    CHIP_SEQ = "chip_seq"
    ATAC_SEQ = "atac_seq"
    TARGETED_PANEL = "targeted_panel"
    OTHER = "other"


class LibrarySource(str, Enum):
    GENOMIC = "GENOMIC"
    TRANSCRIPTOMIC = "TRANSCRIPTOMIC"
    METAGENOMIC = "METAGENOMIC"
    METATRANSCRIPTOMIC = "METATRANSCRIPTOMIC"
    OTHER = "OTHER"


class LibraryStrategy(str, Enum):
    WGS = "WGS"
    AMPLICON = "AMPLICON"
    RNA_SEQ = "RNA-Seq"
    CHIP_SEQ = "ChIP-Seq"
    TARGETED_CAPTURE = "Targeted-Capture"
    OTHER = "OTHER"


class Library(AuditMixin):
    """A sequencing library prepared from a Sample or CultureBatch.

    Both sample_id and batch_id are optional so the same schema covers
    direct-from-sample libraries (e.g., metagenomic DNA) and culture-
    derived libraries (e.g., isolate WGS).  At least one must be supplied.
    """

    library_id: str = Field(
        description="Unique library identifier (e.g., LIB-2024-001)."
    )
    sample_id: Optional[str] = Field(
        default=None,
        description="Parent Sample ID (use when library was prepared directly from a sample).",
    )
    batch_id: Optional[str] = Field(
        default=None,
        description="Parent CultureBatch ID (use when library was prepared from a culture).",
    )
    library_type: LibraryType = Field(
        description="Sequencing assay type / target."
    )
    library_source: LibrarySource = Field(
        default=LibrarySource.GENOMIC,
        description="ENA/SRA library_source controlled vocabulary.",
    )
    library_strategy: LibraryStrategy = Field(
        default=LibraryStrategy.WGS,
        description="ENA/SRA library_strategy controlled vocabulary.",
    )
    library_prep_kit: str = Field(
        description="Commercial kit or in-house protocol name, e.g. 'Nextera XT'."
    )
    insert_size_bp: Optional[int] = Field(
        default=None,
        gt=0,
        description="Expected insert size in base pairs.",
    )
    barcode_sequence: Optional[str] = Field(
        default=None,
        description="Dual-index barcode sequences, format 'i7+i5', e.g. 'ATCACG+CGATGT'.",
    )
    quantification_method: str = Field(
        description="Method used to quantify the library (e.g., 'Qubit', 'qPCR', 'BioAnalyzer')."
    )
    concentration_nm: Optional[float] = Field(
        default=None,
        gt=0,
        description="Library concentration in nanomolar.",
    )
    prepared_date: str = Field(
        description="ISO 8601 date of library preparation (YYYY-MM-DD)."
    )

    @field_validator("prepared_date")
    @classmethod
    def validate_iso_date(cls, v: str) -> str:
        if not re.match(r"^\d{4}-\d{2}-\d{2}$", v):
            raise ValueError(f"prepared_date must be YYYY-MM-DD, got: {v!r}")
        return v

    @field_validator("library_id")
    @classmethod
    def no_whitespace(cls, v: str) -> str:
        if " " in v:
            raise ValueError(f"IDs must not contain spaces, got: {v!r}")
        return v

    def model_post_init(self, __context: object) -> None:
        if self.sample_id is None and self.batch_id is None:
            raise ValueError(
                "Library must have at least one of sample_id or batch_id."
            )
