# Cookbook Results: Tracing a Contaminated Sample

This walkthrough describes the expected output of `python cookbook/run_cookbook.py` against the
synthetic skin-microbiome dataset included in `cookbook/inputs/`.

---

## Study Overview

The cookbook simulates a real-world skin-microbiome cohort study:

| Entity | Count | Details |
|---|---|---|
| Subjects | 12 | SUBJ-001 through SUBJ-012 |
| Samples | 15 | SAMP-001 through SAMP-015 |
| Culture batches | 10 | CB-001 through CB-010 |
| Libraries | 8 | LIB-001 through LIB-008 |
| Sequencing runs | 1 | RUN-2024-001 (NovaSeq 6000) |
| Analysis results | 1 | AR-2024-001 (nf-core/mag v2.5.4) |

**Body sites:** `skin_forearm` and `skin_retroauricular_crease`

**Organisms cultured:**
- *Staphylococcus epidermidis* (NCBI taxon 1282)
- *Cutibacterium acnes* (NCBI taxon 1743)
- *Staphylococcus aureus* (NCBI taxon 1280)

Two subjects were enrolled at each body site to capture paired comparisons between healthy and
diseased skin. The retroauricular crease (behind the ear) is a sebaceous niche known to harbour
*C. acnes* and is clinically relevant in acne research.

---

## Validation Report Summary

MetaBridge validates every record against its Pydantic schema before touching the database. The
table below summarises the outcome for each input file.

| File | Total | Passed | Failed | Failed Rows |
|------|-------|--------|--------|-------------|
| subjects.csv | 12 | 10 | 2 | SUBJ-011 (invalid body_site), SUBJ-012 (invalid consent_date) |
| samples.csv | 15 | 14 | 1 | SAMP-015 (invalid month 13 in collection_date) |
| culture_batches.csv | 10 | 9 | 1 | CB-010 (confirmed contamination with no notes) |
| libraries.csv | 8 | 7 | 1 | LIB-008 (no parent: both sample_id and batch_id empty) |

**Total: 45 records — 40 valid, 5 invalid.**

### Failure Details

**SUBJ-011 — invalid `body_site`**
The field was entered as `"Left arm"`, a free-text description. MetaBridge enforces the NCBI
BioSample controlled vocabulary; the correct value is `skin_forearm`. This is a data-entry error
that would silently corrupt any downstream grouping-by-site analysis if it slipped through.

**SUBJ-012 — invalid `consent_date`**
The date was entered as `"March 1 2024"` (prose format) rather than ISO-8601 `"2024-03-01"`.
MetaBridge rejects any date string that cannot be parsed as `YYYY-MM-DD`, preventing ambiguous
locale-dependent date formats from entering the database.

**SAMP-015 — impossible `collection_date`**
Month `13` does not exist. The value `"2024-13-01"` was likely a transposed day/month entry
(`2024-01-13` was probably intended). MetaBridge catches this at parse time before any calendar
arithmetic is attempted.

**CB-010 — contamination notes required when flag is set**
`contamination_flag` is `confirmed_contamination` but `contamination_notes` is empty. The schema
requires that any batch flagged as `suspected_contamination` or `confirmed_contamination` includes
a notes field explaining the evidence. An empty note on a confirmed-contamination batch is
operationally useless — the validator enforces the policy that lab staff must document their
findings.

**LIB-008 — no parent reference**
Both `sample_id` and `batch_id` are empty. A library record with no traceable origin is
meaningless for provenance purposes. MetaBridge requires at least one parent identifier so the
library can be placed in the provenance graph.

---

## The Contamination Scenario

Understanding this scenario is the central purpose of the cookbook.

### Timeline

1. **2024-01-22** — Subject SUBJ-004 donates two swab samples from their skin forearm:
   - `SAMP-007` (tube A)
   - `SAMP-008` (tube B)

2. **2024-01-28** — Both samples are cultured in TSB medium at 37 °C:
   - `CB-007` from SAMP-007: flagged as **`suspected_contamination`**
     *"Turbid plate with unusual colony morphology; repeat gram stain pending."*
   - `CB-008` from SAMP-008: flagged as **`confirmed_contamination`**
     *"16S rRNA sequencing confirms Bacillus subtilis contamination in S. epidermidis culture.
     Batch discarded."*

3. **CB-008 is discarded.** No library is prepared from it. This is the critical decision point —
   because the batch record exists in MetaBridge, the contamination event is permanently recorded
   and traceable.

4. **2024-02-01 through 2024-02-12** — Libraries are prepared from the clean batches. CB-008
   produces no entry in `libraries.csv`. The contamination chain is severed.

5. **2024-03-15** — RUN-2024-001 is sequenced on the NovaSeq 6000. LIB-001 through LIB-006 are
   included. None of them trace back to CB-008.

### Why This Matters

Without provenance tracking, CB-008's contamination flag lives in a lab notebook or a spreadsheet
cell. By the time a bioinformatician is staring at anomalous assembly statistics in
`outputs/nfcore_mag_results`, the connection between "odd N50 values" and "that batch from January
that had *Bacillus subtilis* in it" is invisible. MetaBridge makes this connection queryable:

```
metabridge trace LIB-001 --show-contamination
```

returns immediately that no contaminated ancestor exists, giving the bioinformatician confidence in
the data. The same command run on a hypothetical library built from CB-008 would surface the
contamination immediately.

---

## Provenance Trace for SAMP-008

Expected CLI output for `metabridge trace SAMP-008`:

```
Provenance of SAMP-008
├── Ancestors (upstream)
│   └── Subject: SUBJ-004
├── Self
│   └── Sample: SAMP-008
└── Descendants (downstream)
    └── CultureBatch: CB-008  [** confirmed_contamination **]
```

Contamination warning:

```
┌─────────────────────────────────────────────────────┐
│  Contamination Warning                              │
│                                                     │
│  1 contaminated node(s) found downstream of        │
│  SAMP-008:                                          │
│    CB-008 (confirmed_contamination)                 │
└─────────────────────────────────────────────────────┘
```

Note: SAMP-008 is the *parent* of CB-008, not its child. The contamination is a downstream event
that occurred during culturing, not an upstream defect in sample collection.

---

## Finding Contaminated Batches

### Tracing CB-008 directly

`metabridge trace CB-008` produces:

```
Provenance of CB-008
├── Ancestors (upstream)
│   ├── Subject:  SUBJ-004
│   └── Sample:   SAMP-008
├── Self
│   └── CultureBatch: CB-008  [** confirmed_contamination **]
└── Descendants (downstream)
    (none — batch was discarded before library preparation)
```

The absence of any downstream node is itself meaningful: it confirms that the lab correctly
terminated the chain and did not let contaminated material enter library prep.

### Confirming a clean library with `contaminated_upstream`

`metabridge contaminated-upstream LIB-003` returns an empty list:

```
Checking contaminated ancestry for LIB-003...
  Trace: LIB-003 -> CB-003 -> SAMP-003 -> SUBJ-003
  Result: no contaminated nodes found upstream.
  LIB-003 is safe to include in analysis.
```

This gives a bioinformatician an auditable, one-command answer to the question:
*"Should I trust the data from this library?"*

---

## Export

After a successful cookbook run, `cookbook/outputs/metadata_export/` contains six TSV files.
The row counts reflect records that passed validation — invalid rows are excluded from storage
and therefore from export.

| File | Rows | Notes |
|------|------|-------|
| subjects.tsv | 10 | SUBJ-011 and SUBJ-012 excluded (failed validation) |
| samples.tsv | 14 | SAMP-015 excluded (invalid collection_date) |
| culture_batches.tsv | 9 | CB-010 excluded (contamination notes missing) |
| libraries.tsv | 7 | LIB-008 excluded (no parent reference) |
| sequencing_runs.tsv | 1 | RUN-2024-001 |
| analysis_results.tsv | 1 | AR-2024-001 |

All TSV files are UTF-8 encoded and include a header row. They are suitable for direct import into
R (`read_tsv`), Python (`pandas.read_csv(..., sep='\t')`), or QIIME 2 metadata manifests.

---

## Lessons Learned

### 1. Catch errors at ingest, not at analysis time

Five records were rejected before reaching the database. Each of those failures — a free-text
body site, a prose date, an impossible month, missing contamination notes, an orphaned library —
would have caused silent data corruption or a confusing runtime error hours or days later in the
analysis pipeline. Validating at ingest converts a mysterious downstream bug into an immediate,
actionable error message pointing at the exact row and field.

### 2. Provenance graphs make contamination events traceable by default

The contamination of CB-008 was documented by the lab technician as a free-text note. Without
MetaBridge, that note is opaque to software. By storing `contamination_flag` and
`contamination_notes` as structured fields in a linked record, MetaBridge can answer
"does this library have any contaminated ancestors?" in a single graph traversal — no spreadsheet
archaeology required.

### 3. The contamination chain stopped at CB-008 because the data model enforced it

Because LIB-008 (the orphaned library with no parent reference) was rejected by validation,
and because no library was ever created from CB-008, the contamination event exists in the graph
as a leaf node with no descendants. MetaBridge did not magically prevent contamination in the
lab — but it gave the data model enough structure that the absence of a downstream library is
a verifiable fact, not an assumption.
