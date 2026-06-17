"""AnalysisResult schema — the final computational output of a SequencingRun."""

from __future__ import annotations

import re
from typing import Any, Optional

from pydantic import Field, field_validator

from metabridge.schemas.base import AuditMixin


class AnalysisResult(AuditMixin):
    """Output of a bioinformatics pipeline applied to a SequencingRun.

    Sits at the end of the provenance chain.  summary_stats accepts any
    dict so pipelines can record pipeline-specific QC (e.g., mapping
    rates, assembly N50) without requiring schema changes.
    """

    result_id: str = Field(
        description="Unique result identifier, e.g. 'AR-2024-001'."
    )
    run_id: str = Field(
        description="SequencingRun ID this result was generated from."
    )
    pipeline_name: str = Field(
        description="Name of the bioinformatics pipeline, e.g. 'nf-core/ampliseq'."
    )
    pipeline_version: str = Field(
        description="Version string of the pipeline, e.g. '2.7.0' or 'commit abc1234'."
    )
    analysis_date: str = Field(
        description="ISO 8601 date the analysis completed (YYYY-MM-DD)."
    )
    output_path: str = Field(
        description="Path or URI to the analysis output directory."
    )
    qc_passed: bool = Field(
        description="True if the result passed all automated QC thresholds."
    )
    summary_stats: Optional[dict[str, Any]] = Field(
        default=None,
        description="Pipeline-specific QC metrics (mapping rate, assembly stats, etc.).",
    )

    @field_validator("analysis_date")
    @classmethod
    def validate_iso_date(cls, v: str) -> str:
        if not re.match(r"^\d{4}-\d{2}-\d{2}$", v):
            raise ValueError(f"analysis_date must be YYYY-MM-DD, got: {v!r}")
        return v

    @field_validator("result_id", "run_id")
    @classmethod
    def no_whitespace(cls, v: str) -> str:
        if " " in v:
            raise ValueError(f"IDs must not contain spaces, got: {v!r}")
        return v
