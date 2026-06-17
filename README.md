# MetaBridge

[![License: GPL v3](https://img.shields.io/badge/License-GPLv3-blue.svg)](LICENSE) [![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue)](pyproject.toml) [![CI](https://github.com/xX-its-amit-Xx/MetaBridge/actions/workflows/ci.yml/badge.svg)](https://github.com/xX-its-amit-Xx/MetaBridge/actions/workflows/ci.yml)

**Lightweight metadata-management layer connecting wet-lab and dry-lab workflows.**

---

## Why MetaBridge?

Sample metadata in most research groups lives scattered across Excel sheets, shared drives, and the memories of whoever set up the experiment. When a sequencing run fails or an unexpected cluster appears in a UMAP, tracing it back to the original tube — its collection date, storage condition, culture medium, or the fact that the batch was contaminated — is a manual, error-prone process. Sheets get renamed, columns drift, and lineage relationships between subjects, samples, cultures, libraries, and runs are never formally recorded. The result is that failures are expensive to diagnose and findings are difficult to reproduce.

MetaBridge solves this by acting as a lightweight validation and provenance layer between your bench protocols and your bioinformatics pipelines. Every record is parsed against a typed Pydantic schema at ingest time, so bad data (missing RIN scores, invalid taxonomy IDs, unrecognized library strategies) is caught before it reaches your pipeline rather than after. Once validated, entities are stored in a local SQLite database with explicit foreign-key relationships, and a directed provenance graph lets you query the complete lineage of any sample — from donor consent through sequencing run to analysis result — in a single command.

MetaBridge is designed around FAIR data principles. Every entity that represents a biological specimen carries NCBI Taxonomy IDs and MIxS v6 fields, and library entities use ENA/SRA controlled vocabularies for `library_source` and `library_strategy`. This means your metadata is ready for submission to public archives from day one, rather than requiring a painful manual mapping exercise at the end of a project. An optional MCP server exposes the provenance graph to LLM-based analysis tools, and a StrainFlow integration generates pipeline-ready sample sheets directly from validated database records.

---

## Installation

```bash
pip install metabridge
# or for development:
git clone https://github.com/xX-its-amit-Xx/MetaBridge.git
cd MetaBridge
pip install -e ".[dev]"
```

Python 3.11 or later is required. The core package depends only on Pydantic, Typer, SQLite (stdlib), and NetworkX. The Streamlit dashboard and MCP server are optional extras:

```bash
pip install "metabridge[dashboard]"   # adds streamlit
pip install "metabridge[mcp]"         # adds mcp
pip install "metabridge[all]"         # everything
```

---

## Quick Start

```bash
# 1. Validate a sample sheet without ingesting
metabridge validate subjects.csv --type subject

# 2. Ingest valid records into the local database
metabridge ingest subjects.csv --type subject --created-by "alice"

# 3. Trace a sample's full lineage
metabridge trace SAMP-008

# 4. Export all metadata to tidy TSV
metabridge export --format tsv --output ./export

# 5. Launch the Streamlit dashboard
metabridge serve
```

Step 1 runs validation-only: it prints a table of any schema violations and exits with a non-zero code if any row fails, making it safe to use as a pre-commit hook or CI step. Step 2 ingests the same file into `metabridge.db` in the current directory (override with `--db`). Step 3 walks the provenance graph from `SAMP-008` outward in both directions, printing every ancestor and descendant entity. Step 4 dumps every table to TSV (or Parquet with `--format parquet`) for downstream analysis. Step 5 opens the interactive dashboard on `localhost:8501`.

---

## Provenance Model

MetaBridge models the standard wet-lab-to-analysis chain as a directed graph. Each node is a validated entity; each edge is a named biological or computational relationship. The graph is stored in the SQLite database and can be rendered as a PNG with `metabridge graph`.

```mermaid
graph LR
    Subject -->|collection| Sample
    Sample -->|culture| CultureBatch
    Sample -->|direct library prep| Library
    CultureBatch -->|library prep| Library
    Library -->|multiplexed onto| SequencingRun
    SequencingRun -->|bioinformatics pipeline| AnalysisResult
```

The directed structure means lineage queries are deterministic: given any node, you can walk upstream to the originating subject or downstream to every analysis result derived from it. The `contamination_flag` on `CultureBatch` propagates through the graph so that any `Library` or `AnalysisResult` derived from a contaminated batch can be flagged automatically.

---

## Schema Overview

| Entity | Key Fields | Why It Exists |
|---|---|---|
| **Subject** | `subject_id`, `consent_date`, `anonymized`, `age_at_collection`, `biological_sex`, `body_site`, `health_status` | Donor-level metadata with built-in consent and anonymization tracking; prevents PII from slipping through to analysis outputs or public submissions |
| **Sample** | `sample_id`, `collection_date`, `collection_method`, `sample_type`, `storage_condition`, `concentration_ng_ul`, `rin_score` | Physical specimen with QC metrics; `storage_condition` and RIN score are critical for interpreting downstream failures such as low-complexity libraries or poor alignment rates |
| **CultureBatch** | `batch_id`, `organism_name`, `ncbi_taxon_id`, `culture_medium`, `contamination_flag`, `contamination_notes` | Microbial culture provenance; `contamination_flag` propagates upstream and downstream through the graph so that all affected libraries and results can be identified without manual searching |
| **Library** | `library_id`, `library_type`, `library_prep_kit`, `barcode_sequence`, `library_source`, `library_strategy` | ENA/SRA-compatible fields; `barcode_sequence` ensures demultiplexing can be re-traced and verified; `library_strategy` drives automated pipeline selection in StrainFlow |
| **SequencingRun** | `run_id`, `platform`, `instrument_model`, `library_ids`, `flowcell_id`, `q30_percent` | Instrument-level QC; `q30_percent` is the standard Illumina quality gate (>80% is the typical pass threshold); `flowcell_id` enables per-run failure investigation when a lane degrades mid-run |
| **AnalysisResult** | `result_id`, `pipeline_name`, `pipeline_version`, `qc_passed`, `summary_stats` | Links computational outputs back to physical samples; `pipeline_version` ensures reproducibility and enables re-analysis comparisons when a pipeline is updated |

---

## Why Each Field Exists

### Subject

- **`consent_date`**: Required for any data that may be submitted to a restricted-access archive (dbGaP, EGA). Recording it at ingest prevents a scramble at submission time.
- **`anonymized`**: Boolean flag that gates downstream export behavior. When `False`, PII fields are redacted from any TSV or Parquet export unless the caller explicitly requests them.
- **`age_at_collection`**: Age rather than date of birth is stored to reduce re-identification risk while preserving the clinical variable that most covariate models require.
- **`body_site`**: Anatomical source is a primary covariate in microbiome and transcriptomic analyses. Storing it on the subject rather than the sample catches cases where the wrong site was recorded in a per-sample sheet.
- **`health_status`**: Free-text field (e.g., "healthy", "IBD", "T2D") used to partition subjects in the dashboard and to annotate public submissions.

### Sample

- **`collection_method`**: Biopsy, swab, blood draw, and BAL produce dramatically different biomass and DNA quality profiles. This field explains a large fraction of variance in `rin_score` and `concentration_ng_ul`.
- **`storage_condition`**: Freeze-thaw cycles and non-optimal storage temperatures degrade nucleic acids. Tracking this at the sample level lets QC failures be attributed to storage rather than biology.
- **`concentration_ng_ul`**: Input into library preparation; values below kit minimums explain low-complexity or failed libraries before any sequencing data is generated.
- **`rin_score`**: RNA Integrity Number (1-10) is the standard measure of RNA quality for RNA-seq. A RIN below 7 typically indicates significant degradation and should trigger a QC flag.

### CultureBatch

- **`ncbi_taxon_id`**: Numeric taxonomy ID rather than free-text organism name prevents the ambiguity of strain-level synonyms and enables direct lookup in NCBI, ENA, and MIxS submissions.
- **`culture_medium`**: Medium composition affects metabolite profiles, gene expression, and antimicrobial susceptibility. This field is essential for interpreting phenotypic assay results derived from the same batch.
- **`contamination_flag`** / **`contamination_notes`**: A contamination event discovered after sequencing can invalidate multiple downstream analyses. Recording it with free-text notes and propagating the flag through the graph lets affected results be quarantined programmatically rather than by word of mouth.

### Library

- **`library_prep_kit`**: Kit version and lot affect GC bias, adapter contamination rates, and duplication levels. Storing the kit name enables batch-correction models to be built and re-applied.
- **`barcode_sequence`**: The actual nucleotide sequence (not just an index name) is stored so that demultiplexing can be repeated or audited independently of the sequencer's sample sheet, and to catch barcode collisions in multiplexed runs.
- **`library_source`** / **`library_strategy`**: ENA controlled vocabulary fields (`GENOMIC`, `TRANSCRIPTOMIC`, `METAGENOMIC`, etc. and `WGS`, `RNA-Seq`, `AMPLICON`, etc.) that are required for public archive submission and drive automated pipeline routing in StrainFlow.

### SequencingRun

- **`platform`** / **`instrument_model`**: Different instruments have different error profiles (Illumina systematic errors, PacBio homopolymer errors). These fields are required for correct adapter trimming and variant calling parameters.
- **`flowcell_id`**: Multiple runs can occur on the same physical flowcell in some platforms. The flowcell ID enables cross-run QC comparisons and correlates with reagent lot numbers for failure investigation.
- **`q30_percent`**: Percentage of bases with Phred quality >= 30 is the single most widely used run-level quality metric. Values below 80% typically warrant re-sequencing before analysis proceeds.

### AnalysisResult

- **`pipeline_name`** / **`pipeline_version`**: Exact version pinning (not just a name) is required for reproducibility. When a pipeline is updated, old results can be compared against new results run on the same inputs.
- **`qc_passed`**: Boolean summary of all pipeline-internal QC steps, computed at ingest time. Downstream consumers can filter on this field without needing to parse `summary_stats`.
- **`summary_stats`**: JSON blob containing pipeline-specific metrics (e.g., mapping rate, duplicate rate, species richness). The schema is intentionally flexible here to accommodate diverse pipeline outputs.

---

## CLI Reference

| Command | Description | Example |
|---|---|---|
| `metabridge validate <file> --type <type>` | Validate a file against its schema without ingesting | `metabridge validate samples.csv --type sample` |
| `metabridge ingest <file> --type <type>` | Parse, validate, and store records in the database | `metabridge ingest samples.csv --type sample --created-by alice` |
| `metabridge trace <id>` | Show the full provenance lineage of any entity | `metabridge trace SAMP-008` |
| `metabridge export --format tsv` | Export all data to TSV or Parquet | `metabridge export --format parquet --output ./parquet` |
| `metabridge graph` | Render the provenance graph as an image | `metabridge graph --output lineage.png` |
| `metabridge serve` | Launch the Streamlit dashboard | `metabridge serve --port 8502` |

All commands accept `--db <path>` to specify a non-default database file and `--verbose` for debug-level logging. Run `metabridge <command> --help` for the full option list.

---

## FAIR & Ontology Support

MetaBridge is designed so that metadata collected during a project is already in the shape required for public archive submission. The following ontology integrations are built in:

- **NCBI Taxonomy IDs**: `CultureBatch.ncbi_taxon_id` and `MIxSFields.ncbi_taxon_id` carry numeric taxon IDs that are validated against a bundled taxonomy cache at ingest. Free-text organism names are accepted alongside the ID for human readability but the numeric ID is the authoritative identifier.

- **MIxS v6 fields**: The `MIxSFields` class covers the core MIxS v6 checklist: `investigation_type`, `lat_lon`, `geo_loc_name`, `collection_date`, `biome` (ENVO term), `seq_meth`, and `nucl_acid_ext`. These fields are optional on every entity but are flagged as warnings when missing if the entity type requires them for ENA submission.

- **ENA/SRA controlled vocabularies**: `Library.library_source` and `Library.library_strategy` are validated against the current ENA controlled vocabulary lists at ingest, so invalid values are caught before a submission attempt.

- **OntologyTerm**: A generic `OntologyTerm(ontology, term_id, label)` triple is available as a field type on any entity. It is used for `body_site` (UBERON), `biome` (ENVO), `health_status` (HP/MONDO), and any custom extension fields added by the user.

---

## Streamlit Dashboard

Launch the dashboard with:

```bash
metabridge serve
# or on a custom port:
metabridge serve --port 8502
```

The dashboard opens at `http://localhost:8501` (or the specified port) and contains five pages:

- **Overview**: Record counts per entity type, a timeline of ingest events, and a summary of QC pass rates across sequencing runs.
- **Sample Browser**: Filterable table of all samples with inline QC indicators. Click any sample to see its full provenance card.
- **Provenance Graph**: Interactive force-directed graph of the full entity network. Nodes are colour-coded by entity type; contaminated nodes are highlighted in red. Pan, zoom, and click to inspect individual records.
- **QC Dashboard**: Per-run `q30_percent` distributions, RIN score histograms, and concentration box plots grouped by collection method or storage condition.
- **Export**: Point-and-click export to TSV or Parquet with optional column filtering and PII redaction.

The dashboard connects to the same `metabridge.db` file used by the CLI. Changes made via the CLI are reflected immediately on refresh.

---

## MCP Integration

The optional MCP server exposes MetaBridge's provenance graph to MCP-compatible LLM clients (Claude Desktop, Claude Code, and any client implementing the Model Context Protocol). Install the extra and start the server:

```bash
pip install "metabridge[mcp]"
python -m metabridge.mcp.tools --db metabridge.db
```

Two tools are registered:

**`trace_sample(entity_id, db_path)`** — returns the full upstream and downstream lineage of any entity as a structured JSON object.

Example response for `trace_sample("SAMP-008", "metabridge.db")`:

```json
{
  "entity_id": "SAMP-008",
  "entity_type": "Sample",
  "ancestors": [
    {
      "entity_id": "SUBJ-003",
      "entity_type": "Subject",
      "relationship": "collection",
      "fields": {
        "consent_date": "2024-03-15",
        "anonymized": true,
        "body_site": "gut",
        "health_status": "IBD"
      }
    }
  ],
  "descendants": [
    {
      "entity_id": "CULT-012",
      "entity_type": "CultureBatch",
      "relationship": "culture",
      "fields": {
        "organism_name": "Bacteroides fragilis",
        "ncbi_taxon_id": 817,
        "contamination_flag": false
      }
    },
    {
      "entity_id": "LIB-021",
      "entity_type": "Library",
      "relationship": "library prep",
      "fields": {
        "library_strategy": "WGS",
        "library_source": "GENOMIC"
      }
    }
  ]
}
```

**`list_samples(db_path, subject_id, body_site, contaminated_only)`** — returns a filtered list of samples matching the given criteria. All filter parameters are optional; omitting them returns all samples.

---

## StrainFlow Integration

`generate_strainflow_samplesheet(db, output_path)` in `metabridge.mcp.tools` creates a StrainFlow-compatible CSV that links every `Library` record back through its `CultureBatch` to its originating `Sample`. The output CSV follows the StrainFlow column specification exactly, so it can be passed directly to a StrainFlow pipeline run without any manual editing.

```python
from metabridge.mcp.tools import generate_strainflow_samplesheet
from metabridge.db import open_db

db = open_db("metabridge.db")
generate_strainflow_samplesheet(db, output_path="strainflow_input.csv")
```

Together, MetaBridge and StrainFlow form a complete wet-to-dry-to-analysis chain: MetaBridge handles the metadata validation and provenance graph from collection through sequencing, and StrainFlow consumes the validated sample sheet to drive the bioinformatics pipeline. Any contamination flags or QC failures recorded in MetaBridge are surfaced as warnings in the StrainFlow run log, closing the feedback loop between bench and compute.

---

## Development

```bash
# Run tests
pytest

# Run tests with coverage
pytest --cov=metabridge --cov-report=term-missing

# Lint
ruff check src/ tests/

# Type check
mypy src/metabridge

# Format
ruff format src/ tests/
```

The test suite uses `pytest` with a temporary in-memory SQLite database for each test session. Fixtures for all six entity types are defined in `tests/conftest.py`. Integration tests that exercise the full ingest-trace-export cycle are in `tests/test_integration.py`.

---

## Contributing

Contributions are welcome. The basic workflow is:

1. Fork the repository on GitHub.
2. Create a feature branch from `main` (`git checkout -b feat/my-feature`).
3. Make your changes, adding tests for any new behaviour.
4. Run the full test suite (`pytest`) and linter (`ruff check src/ tests/`) locally before pushing.
5. Open a pull request against `main`. The CI workflow will run automatically; all checks must pass before merge.
6. For significant changes (new entity types, schema changes, new CLI commands), open an issue first to discuss the design.

Please keep commits focused and write descriptive commit messages. The project follows [Conventional Commits](https://www.conventionalcommits.org/) loosely: `feat:`, `fix:`, `docs:`, `test:`, `refactor:` prefixes are preferred.

---

## License

MetaBridge is released under the **GNU General Public License v3.0**. See [LICENSE](LICENSE) for the full text. In summary: you are free to use, modify, and distribute this software, but any derivative work must also be released under the GPL v3 and must include the source code.
