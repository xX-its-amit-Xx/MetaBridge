"""Subject schema — human-derived primary sample donor."""

from __future__ import annotations

import re
from enum import Enum
from typing import Optional

from pydantic import Field, field_validator

from metabridge.schemas.base import AuditMixin


class BiologicalSex(str, Enum):
    """Reported biological sex of the subject.

    Using 'unknown' rather than leaving blank avoids ambiguity between
    'not collected' and 'genuinely indeterminate'.
    """

    MALE = "male"
    FEMALE = "female"
    INTERSEX = "intersex"
    UNKNOWN = "unknown"


class HealthStatus(str, Enum):
    """Broad health classification at time of sample collection.

    Kept deliberately coarse; detailed clinical metadata belongs in a
    dedicated EHR integration, not in a lightweight metadata manager.
    """

    HEALTHY = "healthy"
    DISEASED = "diseased"
    CARRIER = "carrier"
    UNKNOWN = "unknown"


BODY_SITES = {
    "skin_forearm",
    "skin_dorsal_forearm",
    "skin_antecubital_fossa",
    "skin_forehead",
    "skin_glabella",
    "skin_retroauricular_crease",
    "skin_nares",
    "skin_alar_crease",
    "gut_stool",
    "oral_saliva",
    "oral_tongue",
    "vaginal",
    "nasal",
    "other",
}


class Subject(AuditMixin):
    """A human individual who donated biological samples for a study.

    Consent and anonymization fields are mandatory to encourage correct
    handling of human-derived data from the start.
    """

    subject_id: str = Field(
        description="Stable, anonymous identifier for this subject across the study."
    )
    study_id: str = Field(
        description="Identifier of the parent study or project."
    )
    consent_date: str = Field(
        description="ISO 8601 date on which informed consent was obtained (YYYY-MM-DD)."
    )
    anonymized: bool = Field(
        description="True if all direct identifiers (name, DOB, address) have been removed."
    )
    age_at_collection: Optional[int] = Field(
        default=None,
        ge=0,
        le=130,
        description="Age in full years at time of first sample collection.",
    )
    biological_sex: BiologicalSex = Field(
        default=BiologicalSex.UNKNOWN,
        description="Reported biological sex; use 'unknown' if not collected.",
    )
    ethnicity: Optional[str] = Field(
        default=None,
        description="Self-reported ethnicity string; not validated against a CV.",
    )
    body_site: str = Field(
        description=(
            "Primary body site for sample collection. "
            f"Allowed: {sorted(BODY_SITES)}"
        )
    )
    health_status: HealthStatus = Field(
        default=HealthStatus.UNKNOWN,
        description="Broad health classification at time of collection.",
    )

    @field_validator("consent_date")
    @classmethod
    def validate_iso_date(cls, v: str) -> str:
        if not re.match(r"^\d{4}-\d{2}-\d{2}$", v):
            raise ValueError(f"consent_date must be YYYY-MM-DD, got: {v!r}")
        return v

    @field_validator("body_site")
    @classmethod
    def validate_body_site(cls, v: str) -> str:
        v = v.lower().strip().replace(" ", "_")
        if v not in BODY_SITES:
            raise ValueError(
                f"body_site {v!r} is not in the allowed vocabulary. "
                f"Allowed: {sorted(BODY_SITES)}"
            )
        return v

    @field_validator("subject_id", "study_id")
    @classmethod
    def no_whitespace(cls, v: str) -> str:
        if " " in v:
            raise ValueError(f"IDs must not contain spaces, got: {v!r}")
        return v
