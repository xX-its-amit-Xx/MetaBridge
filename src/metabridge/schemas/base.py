"""Shared base types, audit mixin, and entity enum."""

from __future__ import annotations

import datetime
from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field


class EntityType(str, Enum):
    """Every node type in the provenance graph."""

    SUBJECT = "Subject"
    SAMPLE = "Sample"
    CULTURE_BATCH = "CultureBatch"
    LIBRARY = "Library"
    SEQUENCING_RUN = "SequencingRun"
    ANALYSIS_RESULT = "AnalysisResult"


class AuditMixin(BaseModel):
    """Who created/last-touched this record and when.

    Stored on every entity so we have a full audit trail without a separate
    audit-log table.
    """

    created_by: str = Field(
        description="Username or service account that created this record."
    )
    created_at: datetime.datetime = Field(
        default_factory=datetime.datetime.utcnow,
        description="UTC timestamp of record creation.",
    )
    updated_by: Optional[str] = Field(
        default=None,
        description="Username of the last person to modify this record.",
    )
    updated_at: Optional[datetime.datetime] = Field(
        default=None,
        description="UTC timestamp of the most recent modification.",
    )
    notes: Optional[str] = Field(
        default=None,
        description="Free-text notes that don't fit elsewhere.",
    )
