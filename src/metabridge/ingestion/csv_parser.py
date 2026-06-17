"""Parse messy CSV/XLSX wet-lab sample sheets and Illumina SampleSheets."""
from __future__ import annotations

import csv
import io
from pathlib import Path
from typing import Any

import pandas as pd


def _coerce_value(val: Any) -> Any:
    """Coerce a raw cell value to an appropriate Python type.

    Rules applied in order:
    1. None or pandas NA → None
    2. String is empty, "nan", "none", "na", "n/a" (case-insensitive) → None
    3. Strip whitespace from strings
    4. "true" / "yes" → True
    5. "false" / "no" → False
    6. Try int, then float conversion; fall back to stripped string
    7. Non-string non-None types pass through unchanged.

    Args:
        val: Raw cell value from a parsed spreadsheet.

    Returns:
        Coerced Python value.
    """
    # Handle None and pandas NA sentinels
    if val is None:
        return None
    try:
        if pd.isna(val):
            return None
    except (TypeError, ValueError):
        pass

    # Non-string types pass through (bool must come before int check in Python)
    if not isinstance(val, str):
        return val

    stripped = val.strip()

    # Treat empty / null-like strings as None
    if stripped.lower() in ("", "nan", "none", "na", "n/a"):
        return None

    # Boolean coercions
    if stripped.lower() in ("true", "yes"):
        return True
    if stripped.lower() in ("false", "no"):
        return False

    # Numeric coercions — try int first, then float
    try:
        return int(stripped)
    except ValueError:
        pass
    try:
        return float(stripped)
    except ValueError:
        pass

    return stripped


def _normalize_headers(df: pd.DataFrame) -> pd.DataFrame:
    """Normalise DataFrame column names.

    Strips surrounding whitespace, lowercases, and replaces spaces and
    hyphens with underscores.

    Args:
        df: DataFrame whose columns should be normalised.

    Returns:
        DataFrame with cleaned column names (a new DataFrame is returned;
        the original is not mutated).
    """
    df = df.copy()
    df.columns = (
        df.columns.astype(str)
        .str.strip()
        .str.lower()
        .str.replace(r"[ \-]+", "_", regex=True)
    )
    return df


def parse_csv(path: Path, entity_type: str = "") -> list[dict[str, Any]]:
    """Parse a CSV sample sheet and return a list of coerced row dicts.

    Args:
        path: Filesystem path to the CSV file.
        entity_type: Optional entity label used in error messages.

    Returns:
        List of dicts, one per data row, with coerced values.

    Raises:
        FileNotFoundError: If *path* does not exist.
        ValueError: If the file cannot be parsed.
    """
    if not path.exists():
        raise FileNotFoundError(f"CSV file not found: {path}")

    try:
        df = pd.read_csv(
            path,
            encoding="utf-8-sig",
            keep_default_na=False,
            dtype=str,
        )
    except Exception as exc:
        label = f" ({entity_type})" if entity_type else ""
        raise ValueError(f"Failed to parse CSV{label} at {path}: {exc}") from exc

    df = _normalize_headers(df)

    # Drop rows where every cell is empty/whitespace
    df = df[~df.apply(lambda row: all(str(v).strip() == "" for v in row), axis=1)]

    records: list[dict[str, Any]] = []
    for _, row in df.iterrows():
        records.append({col: _coerce_value(val) for col, val in row.items()})

    return records


def parse_xlsx(
    path: Path,
    entity_type: str = "",
    sheet: str | int = 0,
) -> list[dict[str, Any]]:
    """Parse an XLSX sample sheet and return a list of coerced row dicts.

    Args:
        path: Filesystem path to the XLSX file.
        entity_type: Optional entity label used in error messages.
        sheet: Sheet name or 0-based index (default: first sheet).

    Returns:
        List of dicts, one per data row, with coerced values.

    Raises:
        FileNotFoundError: If *path* does not exist.
        ValueError: If the file cannot be parsed.
    """
    if not path.exists():
        raise FileNotFoundError(f"XLSX file not found: {path}")

    try:
        df = pd.read_excel(
            path,
            sheet_name=sheet,
            engine="openpyxl",
            keep_default_na=False,
            dtype=str,
        )
    except Exception as exc:
        label = f" ({entity_type})" if entity_type else ""
        raise ValueError(f"Failed to parse XLSX{label} at {path}: {exc}") from exc

    df = _normalize_headers(df)

    # Drop rows where every cell is empty/whitespace
    df = df[~df.apply(lambda row: all(str(v).strip() == "" for v in row), axis=1)]

    records: list[dict[str, Any]] = []
    for _, row in df.iterrows():
        records.append({col: _coerce_value(val) for col, val in row.items()})

    return records


def parse_illumina_samplesheet(path: Path) -> dict[str, Any]:
    """Parse an Illumina SampleSheet.csv with section-based layout.

    Expected sections: [Header], [Reads], [Settings], [Data].

    Args:
        path: Filesystem path to the SampleSheet.csv.

    Returns:
        Dictionary with keys ``"header"``, ``"reads"``, ``"settings"``,
        and ``"data"``.

    Raises:
        FileNotFoundError: If *path* does not exist.
        ValueError: If the file does not contain a [Data] section.
    """
    if not path.exists():
        raise FileNotFoundError(f"SampleSheet not found: {path}")

    raw_text = path.read_text(encoding="utf-8-sig")
    # Normalise Windows line endings
    lines = raw_text.replace("\r\n", "\n").replace("\r", "\n").split("\n")

    header_dict: dict[str, str] = {}
    reads_list: list[int] = []
    settings_dict: dict[str, str] = {}
    data_lines: list[str] = []
    found_data_section = False

    current_section: str | None = None

    for raw_line in lines:
        line = raw_line.strip()

        # Detect section headers like [Header], [Data], etc.
        if line.startswith("[") and "]" in line:
            section_name = line[1 : line.index("]")].strip().lower()
            current_section = section_name
            if section_name == "data":
                found_data_section = True
            continue

        if not line:
            continue  # skip blank lines within sections

        if current_section == "header":
            parts = list(csv.reader([line]))[0]
            if len(parts) >= 2 and parts[0].strip():
                header_dict[parts[0].strip()] = parts[1].strip() if len(parts) > 1 else ""

        elif current_section == "reads":
            try:
                reads_list.append(int(line.split(",")[0].strip()))
            except ValueError:
                pass  # skip non-numeric lines gracefully

        elif current_section == "settings":
            parts = list(csv.reader([line]))[0]
            if len(parts) >= 2 and parts[0].strip():
                settings_dict[parts[0].strip()] = parts[1].strip() if len(parts) > 1 else ""

        elif current_section == "data":
            data_lines.append(line)

    if not found_data_section:
        raise ValueError("No [Data] section in SampleSheet")

    # Parse [Data] section: first non-empty line is the header row
    data_records: list[dict[str, str]] = []
    if data_lines:
        reader = csv.DictReader(data_lines)
        for row in reader:
            data_records.append(dict(row))

    return {
        "header": header_dict,
        "reads": reads_list,
        "settings": settings_dict,
        "data": data_records,
    }
