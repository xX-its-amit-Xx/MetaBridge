"""FAIR ontology helpers: NCBI Taxonomy IDs and core ENA/MIxS fields."""

from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field, field_validator


class OntologyTerm(BaseModel):
    """A single controlled-vocabulary term with its source ontology.

    Carrying the ontology name alongside the ID prevents collisions when the
    same integer appears in multiple databases (e.g., NCBI vs. ENVO).
    """

    ontology: str = Field(description="Ontology name, e.g. 'NCBI_Taxonomy', 'ENVO', 'UBERON'.")
    term_id: str = Field(description="Accession within that ontology, e.g. '9606' or 'ENVO:00002030'.")
    label: Optional[str] = Field(default=None, description="Human-readable preferred label.")


class MIxSFields(BaseModel):
    """Minimum Information about any Sequence (MIxS) core fields.

    Subset of GSC MIxS v6 required for ENA/SRA submission of metagenomic
    samples.  All fields are optional at the schema level — downstream
    validators can enforce completeness for specific submission targets.
    """

    investigation_type: Optional[str] = Field(
        default=None,
        description="MIxS investigation_type, e.g. 'metagenome', '16S rRNA gene survey'.",
    )
    project_name: Optional[str] = Field(default=None, description="MIxS project_name.")
    lat_lon: Optional[str] = Field(
        default=None,
        description="WGS84 decimal latitude/longitude, e.g. '42.3601 -71.0589'.",
    )
    geo_loc_name: Optional[str] = Field(
        default=None,
        description="Geographical origin, e.g. 'USA: Boston, MA'.",
    )
    collection_date: Optional[str] = Field(
        default=None,
        description="ISO 8601 collection date, e.g. '2024-03-15'.",
    )
    biome: Optional[OntologyTerm] = Field(
        default=None,
        description="ENVO biome term, e.g. ENVO:00000428 (biome).",
    )
    env_material: Optional[OntologyTerm] = Field(
        default=None,
        description="ENVO environmental material, e.g. ENVO:00002030 (biofilm).",
    )
    seq_meth: Optional[str] = Field(
        default=None,
        description="Sequencing method, e.g. 'Illumina NovaSeq 6000'.",
    )
    nucl_acid_ext: Optional[str] = Field(
        default=None,
        description="Nucleic acid extraction method or kit.",
    )
    ncbi_taxon_id: Optional[int] = Field(
        default=None,
        description="NCBI Taxonomy ID of the primary organism or host.",
    )
    host_taxon_id: Optional[int] = Field(
        default=None,
        description="NCBI Taxonomy ID of the host organism (for host-associated metagenomes).",
    )

    @field_validator("lat_lon")
    @classmethod
    def validate_lat_lon(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return v
        parts = v.strip().split()
        if len(parts) != 2:
            raise ValueError("lat_lon must be two space-separated decimals.")
        try:
            lat, lon = float(parts[0]), float(parts[1])
        except ValueError:
            raise ValueError("lat_lon values must be numeric.")
        if not (-90 <= lat <= 90):
            raise ValueError(f"Latitude {lat} out of range [-90, 90].")
        if not (-180 <= lon <= 180):
            raise ValueError(f"Longitude {lon} out of range [-180, 180].")
        return v
