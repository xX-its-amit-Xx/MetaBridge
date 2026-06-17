"""CultureBatch schema — a microbial culture derived from a Sample."""

from __future__ import annotations

import re
from enum import Enum
from typing import Optional

from pydantic import Field, field_validator, model_validator

from metabridge.schemas.base import AuditMixin


class ContaminationFlag(str, Enum):
    """Contamination status of a culture batch.

    Using an enum rather than a plain bool preserves the 'suspected' state,
    which is common in practice and important for triage workflows.
    """

    CLEAN = "clean"
    SUSPECTED = "suspected_contamination"
    CONFIRMED = "confirmed_contamination"
    NOT_ASSESSED = "not_assessed"


class CultureMedium(str, Enum):
    LB = "LB"
    TSB = "TSB"
    BHI = "BHI"
    MRS = "MRS"
    M9_MINIMAL = "M9_minimal"
    YEPD = "YEPD"
    COLUMBIA_BLOOD = "columbia_blood"
    CHROMOGENIC_AGAR = "chromogenic_agar"
    CUSTOM = "custom"


class CultureBatch(AuditMixin):
    """A batch of microbial culture grown from a Sample.

    The contamination_flag field is the key node for the provenance
    "trace contaminated sample" scenario described in RESULTS.md.
    Flagging a batch here propagates backwards through the graph to the
    source Sample and Subject, and forwards to any Libraries derived from
    this batch.
    """

    batch_id: str = Field(
        description="Unique identifier for this culture batch (e.g., CB-2024-001)."
    )
    sample_id: str = Field(
        description="Parent Sample ID from which this culture was initiated."
    )
    organism_name: str = Field(
        description="Canonical species name, e.g. 'Staphylococcus epidermidis'."
    )
    ncbi_taxon_id: Optional[int] = Field(
        default=None,
        gt=0,
        description="NCBI Taxonomy ID for the cultured organism.",
    )
    culture_medium: CultureMedium = Field(
        description="Growth medium used for this batch."
    )
    custom_medium_description: Optional[str] = Field(
        default=None,
        description="Required when culture_medium == CUSTOM.",
    )
    incubation_temp_c: float = Field(
        ge=-20.0,
        le=121.0,
        description="Incubation temperature in degrees Celsius.",
    )
    incubation_time_h: float = Field(
        gt=0,
        description="Total incubation time in hours.",
    )
    passage_number: int = Field(
        ge=0,
        description="Number of passages since the original primary culture (0 = primary).",
    )
    culture_date: str = Field(
        description="ISO 8601 date on which this culture was started (YYYY-MM-DD)."
    )
    contamination_flag: ContaminationFlag = Field(
        default=ContaminationFlag.NOT_ASSESSED,
        description="Contamination status assessed at or after culture.",
    )
    contamination_notes: Optional[str] = Field(
        default=None,
        description="Details of contamination evidence (required when flagged).",
    )

    @field_validator("culture_date")
    @classmethod
    def validate_iso_date(cls, v: str) -> str:
        if not re.match(r"^\d{4}-\d{2}-\d{2}$", v):
            raise ValueError(f"culture_date must be YYYY-MM-DD, got: {v!r}")
        return v

    @field_validator("batch_id", "sample_id")
    @classmethod
    def no_whitespace(cls, v: str) -> str:
        if " " in v:
            raise ValueError(f"IDs must not contain spaces, got: {v!r}")
        return v

    @model_validator(mode="after")
    def contamination_notes_required_when_flagged(self) -> "CultureBatch":
        if self.contamination_flag in (
            ContaminationFlag.SUSPECTED,
            ContaminationFlag.CONFIRMED,
        ) and not self.contamination_notes:
            raise ValueError(
                "contamination_notes is required when contamination_flag is "
                f"'{self.contamination_flag.value}'."
            )
        return self

    @model_validator(mode="after")
    def custom_medium_requires_description(self) -> "CultureBatch":
        if self.culture_medium == CultureMedium.CUSTOM and not self.custom_medium_description:
            raise ValueError(
                "custom_medium_description is required when culture_medium == 'custom'."
            )
        return self
