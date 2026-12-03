"""Module: Reference Data (reference folder status, imports, explorer, traceability)."""
import tempfile
from pathlib import Path, PureWindowsPath
import pandas as pd
import plotly.express as px
import streamlit as st
import config
from core import version_manager as vm
from utils.i18n import tr
from views._theme import kpi
import os

C = config.COLORS


def render():
    st.subheader("Reference Data")
    st.caption(tr("Official UNSD files: {urls}").format(urls=" · ".join(config.UNSD_URLS)))
    scan = st.session_state.get("ref_scan", {})
    with st.expander("Reference folder", expanded=not vm.installed_revisions()):
        st.caption(tr("Folder: {path}").format(path=scan.get("folder", config.REFERENCE_DIR)))
        if scan.get("files"):
            st.dataframe(pd.DataFrame(scan["files"]), width="stretch", hide_index=True)
            st.caption(tr("{n} file(s) loaded, {u} unrecognized, {e} error(s).").format(
                n=scan["loaded"], u=scan["unrecognized"], e=scan["errors"]))
        else:
            st.info("No file found in the reference folder. Copy your CSV/Excel files there, named for example ISIC_Rev5_structure.csv, ISIC_Rev4_structure.csv, ISIC_Rev5_notes.csv, ISIC_Rev4_to_Rev5_correspondence.xlsx, then rescan.")
        if st.button("Rescan the folder"):
            from core.reference_loader import auto_load
            st.session_state["ref_scan"] = auto_load()
            st.rerun()
    inst = vm.installed_revisions()
    cols = st.columns(len(config.SUPPORTED_REVISIONS))
    for col, rev in zip(cols, config.SUPPORTED_REVISIONS):
        kpi(col, inst.get(rev, tr("Not installed")), tr("ISIC {rev} categories").format(rev=rev))
    with st.expander("Import an official structure file", expanded=not inst):
        rev = st.selectbox("Revision", config.SUPPORTED_REVISIONS)
        up = st.file_uploader("CSV / Excel : format normalisé (code, title), fichier UNSD CSV/TXT ou Excel", type=["csv", "xlsx"])
        url = st.text_input("Source URL", config.UNSD_URLS[0])
        label = st.text_input("Version label", "")
        if up and st.button("Import", type="primary"):
            tmp = Path(tempfile.mkdtemp()) / up.name
            tmp.write_bytes(up.getvalue())
            try:
                n = vm.import_structure(tmp, rev, url, label)
                from core.reference_loader import auto_load
                st.session_state["ref_scan"] = auto_load()
                st.session_state.pop("indiv", None)
                st.session_state.pop("bulk", None)
                st.success(tr("{n} categories imported for ISIC {rev}.").format(n=n, rev=rev))
            except Exception as e:
                st.error(str(e))
    with st.expander("Import explanatory notes (includes / excludes / explanatory)"):
        nrev = st.selectbox("Revision", config.SUPPORTED_REVISIONS, key="notes_rev")
        nup = st.file_uploader("CSV / Excel : code + colonnes includes/excludes/explanatory, ou code, note_type, text",
                               type=["csv", "txt", "xlsx"], key="notes_up")
        st.caption(tr("Notes currently stored for {rev}: {n}").format(rev=nrev, n=vm.notes_count(nrev)))
        if nup and st.button("Import notes", type="primary"):
            tmp = Path(tempfile.mkdtemp()) / nup.name
            tmp.write_bytes(nup.getvalue())
            try:
                r = vm.import_notes(tmp, nrev)
                st.session_state.pop("indiv", None)
                st.session_state.pop("bulk", None)
                st.success(tr("{n} notes imported for {c} categories.").format(n=r["notes_imported"], c=r["categories_with_notes"]))
                if r["unknown_count"]:
                    st.warning(tr("{n} codes not found in ISIC {rev}, e.g. {ex}").format(n=r["unknown_count"], rev=nrev, ex=r["unknown_codes"][:8]))
            except Exception as e:
                st.error(str(e))
    rev = st.selectbox("Explore revision", config.SUPPORTED_REVISIONS, key="explore")
    df = vm.get_categories(rev)
    if df.empty:
        st.markdown(f"<p class='empty'>{tr('Reference dataset not yet installed for this revision.')}</p>", unsafe_allow_html=True)
    else:
        lvl = st.multiselect("Level", ["section", "division", "group", "class"], ["section", "division"])
        q = st.text_input("Search code or title")
        v = df[df["level"].isin(lvl)]
        if q:
            v = v[v["code"].str.contains(q, case=False) | v["title"].str.contains(q, case=False)]
        st.dataframe(v, width="stretch", hide_index=True)
        cnt = df["level"].value_counts().reset_index()
        st.plotly_chart(px.bar(cnt, x="level", y="count", color_discrete_sequence=[C["blue"]]), width="stretch")
    st.subheader("Source traceability")
    src = vm.list_sources()

    if not src.empty:
        display = src.copy()

        def check_path_status(value):
            if pd.isna(value):
                return "path not available in this installation"

            if not isinstance(value, (str, os.PathLike)):
                return "path not available in this installation"

            value = str(value).strip()

            if not value:
                return "path not available in this installation"

            try:
                candidate = Path(value)
                # New records are relative to the reference folder. Legacy absolute
                # Windows paths are kept as historical values until auto_load repairs them.
                if not candidate.is_absolute() and not PureWindowsPath(value).is_absolute():
                    candidate = config.REFERENCE_DIR / candidate

                return (
                    "available"
                    if candidate.exists()
                    else "path not available in this installation"
                )
            except (OSError, ValueError, TypeError):
                return "path not available in this installation"

        if "stored_path" in display.columns:
            display["path_status"] = display["stored_path"].apply(
                check_path_status
            )
        else:
            display["path_status"] = (
                "path not available in this installation"
            )

        st.dataframe(display, width="stretch", hide_index=True)

    else:
        st.markdown(
            f"<p class='empty'>{tr('No source recorded.')}</p>",
            unsafe_allow_html=True
        )
