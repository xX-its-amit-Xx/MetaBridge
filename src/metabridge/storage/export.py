"""Export MetaBridge data to TSV and Parquet files."""
from __future__ import annotations

import json
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

if TYPE_CHECKING:
    from metabridge.storage.database import MetaBridgeDB


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _records_to_df(
    records: list[Any],
    json_fields: dict[str, str] | None = None,
) -> pd.DataFrame:
    """Convert a list of SQLModel records to a :class:`pandas.DataFrame`.

    Parameters
    ----------
    records:
        List of SQLModel table-model instances (e.g. ``SubjectRecord``).
    json_fields:
        Optional mapping of *column_name* -> *display_name*.  For each
        entry the column is deserialised from a JSON string and its value
        is stored as a Python ``str()`` representation under the new
        display_name key.  The original JSON column is retained as-is.

    Returns
    -------
    pandas.DataFrame
        Empty DataFrame (zero rows) if *records* is empty.
    """
    if not records:
        return pd.DataFrame()

    rows = [r.model_dump() for r in records]
    df = pd.DataFrame(rows)

    if json_fields:
        for json_col, display_col in json_fields.items():
            if json_col in df.columns:
                df[display_col] = df[json_col].apply(
                    lambda v: str(json.loads(v)) if v is not None else None
                )

    return df


# ---------------------------------------------------------------------------
# Entity-type registry
# ---------------------------------------------------------------------------

_ENTITY_TYPES = (
    "subject",
    "sample",
    "culture_batch",
    "library",
    "sequencing_run",
    "analysis_result",
)

# JSON fields that need to be surfaced as human-readable columns
_JSON_FIELDS: dict[str, dict[str, str]] = {
    "sequencing_run": {"library_ids_json": "library_ids"},
    "analysis_result": {"summary_stats_json": "summary_stats"},
}


def _fetch_records(db: "MetaBridgeDB", entity_type: str) -> list[Any]:
    """Return the list of DB records for *entity_type*."""
    fetchers = {
        "subject": db.list_subjects,
        "sample": db.list_samples,
        "culture_batch": db.list_culture_batches,
        "library": db.list_libraries,
        "sequencing_run": db.list_sequencing_runs,
        "analysis_result": db.list_analysis_results,
    }
    return fetchers[entity_type]()


def _resolve_entity_types(entity_type: str) -> list[str]:
    """Return the list of entity type strings to process for *entity_type*."""
    if entity_type == "all":
        return list(_ENTITY_TYPES)
    if entity_type not in _ENTITY_TYPES:
        raise ValueError(
            f"Unknown entity_type {entity_type!r}. "
            f"Must be one of {_ENTITY_TYPES} or 'all'."
        )
    return [entity_type]


# ---------------------------------------------------------------------------
# TSV export
# ---------------------------------------------------------------------------

def export_to_tsv(
    db: "MetaBridgeDB",
    output_path: Path,
    entity_type: str = "all",
) -> list[Path]:
    """Export MetaBridge records to tab-separated value files.

    Parameters
    ----------
    db:
        Open :class:`~metabridge.storage.database.MetaBridgeDB` instance.
    output_path:
        Directory where TSV files will be written.  Created if absent.
    entity_type:
        One of the six entity type strings, or ``"all"`` to export every
        entity type.

    Returns
    -------
    list[Path]
        Absolute paths of every TSV file written.
    """
    output_path = Path(output_path)
    output_path.mkdir(parents=True, exist_ok=True)

    written: list[Path] = []
    for etype in _resolve_entity_types(entity_type):
        records = _fetch_records(db, etype)
        json_fields = _JSON_FIELDS.get(etype)
        df = _records_to_df(records, json_fields=json_fields)

        dest = output_path / f"{etype}.tsv"
        df.to_csv(dest, sep="\t", index=False)
        written.append(dest)

    return written


# ---------------------------------------------------------------------------
# Parquet export
# ---------------------------------------------------------------------------

def export_to_parquet(
    db: "MetaBridgeDB",
    output_path: Path,
    entity_type: str = "all",
) -> list[Path]:
    """Export MetaBridge records to Apache Parquet files.

    Parameters
    ----------
    db:
        Open :class:`~metabridge.storage.database.MetaBridgeDB` instance.
    output_path:
        Directory where Parquet files will be written.  Created if absent.
    entity_type:
        One of the six entity type strings, or ``"all"`` to export every
        entity type.

    Returns
    -------
    list[Path]
        Absolute paths of every Parquet file written.
    """
    output_path = Path(output_path)
    output_path.mkdir(parents=True, exist_ok=True)

    written: list[Path] = []
    for etype in _resolve_entity_types(entity_type):
        records = _fetch_records(db, etype)
        json_fields = _JSON_FIELDS.get(etype)
        df = _records_to_df(records, json_fields=json_fields)

        dest = output_path / f"{etype}.parquet"
        if df.empty:
            # Write an empty Parquet file with no schema rather than failing
            table = pa.table({})
        else:
            # Convert datetime columns to strings so pyarrow is not confused by
            # mixed-tz or naïve datetimes stored in SQLite.
            for col in df.select_dtypes(include=["datetime64[ns]", "datetimetz"]).columns:
                df[col] = df[col].astype(str)
            table = pa.Table.from_pandas(df, preserve_index=False)

        pq.write_table(table, dest)
        written.append(dest)

    return written


# ---------------------------------------------------------------------------
# Unified export entry point
# ---------------------------------------------------------------------------

def export_all(
    db: "MetaBridgeDB",
    output_path: Path,
    fmt: str = "tsv",
) -> list[Path]:
    """Export all MetaBridge data to either TSV or Parquet.

    Parameters
    ----------
    db:
        Open :class:`~metabridge.storage.database.MetaBridgeDB` instance.
    output_path:
        Directory where output files will be written.
    fmt:
        ``"tsv"`` (default) or ``"parquet"``.

    Returns
    -------
    list[Path]
        Absolute paths of every file written.

    Raises
    ------
    ValueError
        If *fmt* is not ``"tsv"`` or ``"parquet"``.
    """
    if fmt == "tsv":
        return export_to_tsv(db, output_path, entity_type="all")
    elif fmt == "parquet":
        return export_to_parquet(db, output_path, entity_type="all")
    else:
        raise ValueError(
            f"Unsupported export format {fmt!r}. Must be one of ('tsv', 'parquet')."
        )
