"""MetaBridge Streamlit dashboard."""
from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path
from typing import Any

import pandas as pd
import streamlit as st

st.set_page_config(
    page_title="MetaBridge",
    page_icon="🧬",
    layout="wide",
    initial_sidebar_state="expanded",
)


def _get_db_path() -> str:
    args = sys.argv[1:]
    for i, arg in enumerate(args):
        if arg == "--db" and i + 1 < len(args):
            return args[i + 1]
    return "metabridge.db"


DB_PATH = _get_db_path()

_CONTAMINATION_COLORS = {
    "clean": "🟢",
    "suspected_contamination": "🟡",
    "confirmed_contamination": "🔴",
    "not_assessed": "⚪",
    # shorter aliases that may appear in data
    "suspected": "🟡",
    "confirmed": "🔴",
}


@st.cache_resource
def load_db(db_path: str):
    from metabridge.storage.database import MetaBridgeDB
    return MetaBridgeDB(db_path)


def _try_load_db():
    try:
        return load_db(DB_PATH)
    except Exception as exc:
        st.info(f"No database found at '{DB_PATH}'. Start by ingesting data with `metabridge ingest`. ({exc})")
        return None


def _df_from_list(records: list) -> pd.DataFrame:
    if not records:
        return pd.DataFrame()
    return pd.DataFrame([r.__dict__ if hasattr(r, "__dict__") else dict(r) for r in records])


# ---------------------------------------------------------------------------
# Sidebar navigation
# ---------------------------------------------------------------------------
with st.sidebar:
    st.header("🧬 MetaBridge")
    st.caption(f"DB: {DB_PATH}")
    st.divider()
    page = st.radio(
        "Navigate",
        options=[
            "Overview",
            "Subjects",
            "Samples",
            "Culture Batches",
            "Libraries",
            "Sequencing Runs",
            "Analysis Results",
            "Provenance Graph",
        ],
        label_visibility="collapsed",
    )

# ---------------------------------------------------------------------------
# Overview page
# ---------------------------------------------------------------------------
if page == "Overview":
    st.subheader("Overview")

    db = _try_load_db()
    if db is None:
        st.stop()

    subjects = db.list_subjects()
    samples = db.list_samples()
    batches = db.list_culture_batches()
    libraries = db.list_libraries()
    runs = db.list_sequencing_runs()
    results = db.list_analysis_results()

    col1, col2, col3 = st.columns(3)
    col1.metric("Subjects", len(subjects))
    col2.metric("Samples", len(samples))
    col3.metric("Culture Batches", len(batches))

    col4, col5, col6 = st.columns(3)
    col4.metric("Libraries", len(libraries))
    col5.metric("Sequencing Runs", len(runs))
    col6.metric("Analysis Results", len(results))

    # Contamination warning
    contaminated_batches = [
        b for b in batches
        if b.contamination_flag not in ("clean", "not_assessed")
    ]
    if contaminated_batches:
        st.warning(
            f"⚠️ {len(contaminated_batches)} culture batch(es) have a contamination flag."
        )

    st.divider()

    tabs = st.tabs(["Subjects", "Samples", "Culture Batches", "Libraries", "Sequencing Runs", "Analysis Results"])

    entity_lists = [subjects, samples, batches, libraries, runs, results]
    for tab, entity_list in zip(tabs, entity_lists):
        with tab:
            if not entity_list:
                st.info("No records found.")
            else:
                df = _df_from_list(entity_list[-10:])
                st.dataframe(df, use_container_width=True)

# ---------------------------------------------------------------------------
# Subjects page
# ---------------------------------------------------------------------------
elif page == "Subjects":
    st.subheader("Subjects")

    db = _try_load_db()
    if db is None:
        st.stop()

    subjects = db.list_subjects()
    df = _df_from_list(subjects)

    filter_text = st.text_input("Filter by ID", placeholder="Enter text to filter…")
    if filter_text and not df.empty:
        mask = df.apply(
            lambda col: col.astype(str).str.contains(filter_text, case=False, na=False)
        ).any(axis=1)
        df = df[mask]

    if df.empty:
        st.info("No subjects found.")
    else:
        st.dataframe(df, use_container_width=True)

# ---------------------------------------------------------------------------
# Samples page
# ---------------------------------------------------------------------------
elif page == "Samples":
    st.subheader("Samples")

    db = _try_load_db()
    if db is None:
        st.stop()

    samples = db.list_samples()
    df = _df_from_list(samples)

    filter_text = st.text_input("Filter by ID", placeholder="Enter text to filter…")
    if filter_text and not df.empty:
        mask = df.apply(
            lambda col: col.astype(str).str.contains(filter_text, case=False, na=False)
        ).any(axis=1)
        df = df[mask]

    if df.empty:
        st.info("No samples found.")
    else:
        st.dataframe(df, use_container_width=True)

# ---------------------------------------------------------------------------
# Culture Batches page
# ---------------------------------------------------------------------------
elif page == "Culture Batches":
    st.subheader("Culture Batches")

    db = _try_load_db()
    if db is None:
        st.stop()

    batches = db.list_culture_batches()
    df = _df_from_list(batches)

    filter_text = st.text_input("Filter by ID", placeholder="Enter text to filter…")
    if filter_text and not df.empty:
        mask = df.apply(
            lambda col: col.astype(str).str.contains(filter_text, case=False, na=False)
        ).any(axis=1)
        df = df[mask]

    if not df.empty and "contamination_flag" in df.columns:
        df["status_color"] = df["contamination_flag"].map(
            lambda v: _CONTAMINATION_COLORS.get(str(v), "⚪")
        )

    if df.empty:
        st.info("No culture batches found.")
    else:
        st.dataframe(df, use_container_width=True)

# ---------------------------------------------------------------------------
# Libraries page
# ---------------------------------------------------------------------------
elif page == "Libraries":
    st.subheader("Libraries")

    db = _try_load_db()
    if db is None:
        st.stop()

    libraries = db.list_libraries()
    df = _df_from_list(libraries)

    filter_text = st.text_input("Filter by ID", placeholder="Enter text to filter…")
    if filter_text and not df.empty:
        mask = df.apply(
            lambda col: col.astype(str).str.contains(filter_text, case=False, na=False)
        ).any(axis=1)
        df = df[mask]

    if df.empty:
        st.info("No libraries found.")
    else:
        st.dataframe(df, use_container_width=True)

# ---------------------------------------------------------------------------
# Sequencing Runs page
# ---------------------------------------------------------------------------
elif page == "Sequencing Runs":
    st.subheader("Sequencing Runs")

    db = _try_load_db()
    if db is None:
        st.stop()

    runs = db.list_sequencing_runs()
    df = _df_from_list(runs)

    filter_text = st.text_input("Filter by ID", placeholder="Enter text to filter…")
    if filter_text and not df.empty:
        mask = df.apply(
            lambda col: col.astype(str).str.contains(filter_text, case=False, na=False)
        ).any(axis=1)
        df = df[mask]

    if df.empty:
        st.info("No sequencing runs found.")
    else:
        st.dataframe(df, use_container_width=True)

# ---------------------------------------------------------------------------
# Analysis Results page
# ---------------------------------------------------------------------------
elif page == "Analysis Results":
    st.subheader("Analysis Results")

    db = _try_load_db()
    if db is None:
        st.stop()

    results = db.list_analysis_results()
    df = _df_from_list(results)

    filter_text = st.text_input("Filter by ID", placeholder="Enter text to filter…")
    if filter_text and not df.empty:
        mask = df.apply(
            lambda col: col.astype(str).str.contains(filter_text, case=False, na=False)
        ).any(axis=1)
        df = df[mask]

    if df.empty:
        st.info("No analysis results found.")
    else:
        st.dataframe(df, use_container_width=True)

# ---------------------------------------------------------------------------
# Provenance Graph page
# ---------------------------------------------------------------------------
elif page == "Provenance Graph":
    st.subheader("Provenance Graph")

    db = _try_load_db()
    if db is None:
        st.stop()

    left_col, right_col = st.columns([1, 2])

    with left_col:
        entity_id_input = st.text_input("Entity ID to trace", placeholder="e.g. SUBJ-001")
        trace_button = st.button("Trace", type="primary")

    with right_col:
        if entity_id_input and trace_button:
            try:
                graph = db.build_provenance_graph()
                if entity_id_input not in graph:
                    st.warning(f"Entity '{entity_id_input}' not found in provenance graph.")
                else:
                    result = graph.trace(entity_id_input)
                    ancestors = result.get("ancestors", [])
                    self_nodes = result.get("self", [])
                    descendants = result.get("descendants", [])

                    a_col, s_col, d_col = st.columns(3)

                    with a_col:
                        st.markdown("**Ancestors**")
                        if ancestors:
                            for n in ancestors:
                                st.write(f"• {n.entity_type}: `{n.node_id}`")
                        else:
                            st.write("_(none)_")

                    with s_col:
                        st.markdown("**Self**")
                        for n in self_nodes:
                            st.write(f"• {n.entity_type}: `{n.node_id}`")
                        if not self_nodes:
                            st.write(f"`{entity_id_input}`")

                    with d_col:
                        st.markdown("**Descendants**")
                        if descendants:
                            for n in descendants:
                                st.write(f"• {n.entity_type}: `{n.node_id}`")
                        else:
                            st.write("_(none)_")

                    contaminated = graph.contaminated_upstream(entity_id_input)
                    if contaminated:
                        for n in contaminated:
                            flag = n.attributes.get("contamination_flag", "unknown")
                            notes = n.attributes.get("contamination_notes", "")
                            st.error(
                                f"⚠️ Contaminated ancestor: `{n.node_id}` ({n.entity_type}) "
                                f"— flag: **{flag}**"
                                + (f"\n\nNotes: {notes}" if notes else "")
                            )
            except Exception as exc:
                st.error(f"Error tracing entity: {exc}")

    st.divider()
    st.markdown("**Full Provenance Graph**")

    try:
        graph = db.build_provenance_graph()
        if len(graph) == 0:
            st.info("No data in the database yet. Ingest some records first.")
        else:
            with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tmp:
                tmp_path = tmp.name
            graph.render(tmp_path, title="MetaBridge Provenance Graph")
            img_path = Path(tmp_path)
            if img_path.exists() and img_path.stat().st_size > 0:
                st.image(str(img_path), use_container_width=True)
            else:
                st.warning("Graph image could not be rendered.")
    except Exception as exc:
        st.warning(f"Could not render provenance graph: {exc}")
