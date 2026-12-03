"""Streamlit view for Module 2 (National–ISIC mapping). Logic lives in core/mapping_engine.py."""
import pandas as pd
import plotly.express as px
import streamlit as st
from utils.i18n import tr
import config
from core import mapping_engine as me
from core import version_manager as vm
from core.classification_engine import ClassificationEngine
from utils import audit_logger as audit
from views._semantic import semantic_toggle
from utils.export_manager import to_csv_bytes, to_excel_bytes
from utils.file_handler import read_dataset

LANGS = {"English": "en", "Français": "fr", "العربية": "ar"}


def import_tab():
    up = st.file_uploader("National classification (Excel / CSV)", type=["csv", "xlsx", "xls"], key="nat_up")
    if not up:
        return
    try:
        df = read_dataset(up)
    except Exception as e:
        st.error(str(e))
        return
    st.dataframe(df.head(15), width="stretch")
    none = ["(none)"]
    c = st.columns(3)
    code = c[0].selectbox("Code column", df.columns)
    title = c[1].selectbox("Title column", df.columns, index=min(1, len(df.columns) - 1))
    notes = c[2].selectbox("Notes (optional)", none + list(df.columns))
    c = st.columns(4)
    level = c[0].selectbox("Level (optional)", none + list(df.columns))
    parent = c[1].selectbox("Parent code (optional)", none + list(df.columns))
    name = c[2].text_input("Classification name", "")
    ver = c[3].text_input("Version", "")
    if st.button("Save national classification", type="primary"):
        try:
            n = lambda x: None if x == "(none)" else x
            cid = me.save_national(df, name, ver, code, title, n(notes), n(level), n(parent))
            st.success(tr("Saved ({n} rows, id {cid}).").format(n=len(df), cid=cid))
        except Exception as e:
            st.error(str(e))


def map_tab(nat):
    if nat.empty:
        st.info("Import a national classification first.")
        return
    labels = {f"{r['name']} {r['version']} ({r['n_codes']} codes)": r["id"] for _, r in nat.iterrows()}
    c = st.columns(3)
    pick = c[0].selectbox("Source national classification", list(labels))
    rev = c[1].selectbox("Target ISIC version", config.SUPPORTED_REVISIONS, key="m_rev")
    lang = c[2].selectbox("National title language", list(LANGS), key="m_lang")
    c = st.columns(3)
    top_k = c[0].slider("Max candidates", 1, 5, 3, key="m_k")
    min_s = c[1].slider("Minimum similarity (below = no correspondence)", 0.25, 0.9, 0.45, 0.05)
    use_notes = c[2].checkbox("Use notes in matching", False)
    off_up = st.file_uploader("Official correspondence table (optional; columns national_code, isic_code)",
                              type=["csv", "xlsx"], key="off_up")
    use_sem = semantic_toggle()
    if st.button("Run mapping", type="primary"):
        inst = vm.installed_revisions()
        if rev not in inst:
            st.warning(tr("ISIC {rev} reference data is not installed.").format(rev=rev))
            return
        try:
            cid = labels[pick]
            nd = me.load_national(cid)
            cats = vm.get_categories(rev)
            official = read_dataset(off_up) if off_up else None
            eng = ClassificationEngine.from_db(rev, semantic="auto" if use_sem else "off")
            bar = st.progress(0.0)
            res = me.map_national(eng, nd, "code", "title", dict(zip(cats.code, cats.title)), LANGS[lang],
                                  top_k, min_s, official, "notes" if use_notes else None, bar.progress)
            me.save_mappings(res, cid, rev)
            bar.progress(1.0)
            st.session_state["map_sel"] = (cid, rev)
            st.success("Mapping done. Review it in the next tab.")
            counts = res.drop_duplicates("National_Code")["Mapping_Type"].value_counts().reset_index()
            st.plotly_chart(px.bar(counts, x="Mapping_Type", y="count", color_discrete_sequence=[config.COLORS["blue"]]),
                            width="stretch")
        except Exception as e:
            st.error(str(e))


def review_tab(nat):
    if nat.empty:
        st.info("Nothing to review yet.")
        return
    labels = {f"{r['name']} {r['version']}": r["id"] for _, r in nat.iterrows()}
    c = st.columns(2)
    pick = c[0].selectbox("National classification", list(labels), key="r_pick")
    rev = c[1].selectbox("ISIC version", config.SUPPORTED_REVISIONS, key="r_rev")
    df = me.load_mappings(labels[pick], rev)
    if df.empty:
        st.info("No mapping yet for this selection.")
        return
    f = st.columns(2)
    types = f[0].multiselect("Mapping type", me.MAPPING_TYPES)
    stat = f[1].multiselect("Validation status", sorted(df["Validation_Status"].unique()))
    v = df[df["Mapping_Type"].isin(types)] if types else df
    v = v[v["Validation_Status"].isin(stat)] if stat else v
    st.caption("'suggested' = machine proposal · 'official' = user-supplied official table · "
               "'validated'/'modified' = expert decision.")
    st.dataframe(v, width="stretch", hide_index=True)
    with st.expander("Expert decision"):
        mid = st.selectbox("Mapping_ID", v["Mapping_ID"].tolist()) if len(v) else None
        c = st.columns(3)
        new = c[0].text_input("Corrected ISIC code (Modify)")
        mt = c[1].selectbox("Mapping type (Modify)", ["(unchanged)"] + me.MAPPING_TYPES)
        expert = c[2].text_input("Expert")
        comment = st.text_input("Comment")
        b = st.columns(3)
        for col, act, lab in zip(b, ("accept", "modify", "reject"), ("Accept", "Modify", "Reject")):
            if col.button(lab, key=f"mb{act}") and mid is not None:
                try:
                    audit.record_mapping_decision(int(mid), act, new, None if mt == "(unchanged)" else mt, expert, comment)
                    st.success("Decision recorded. Reload the tab to refresh the table.")
                except ValueError as e:
                    st.error(str(e))
    out = df.drop(columns="Mapping_ID")
    d = st.columns(2)
    d[0].download_button("Download CSV", to_csv_bytes(out), "national_isic_mapping.csv", "text/csv")
    d[1].download_button("Download Excel", to_excel_bytes(out, "Mapping"), "national_isic_mapping.xlsx")


def render():
    st.subheader("National–ISIC Mapping Engine")
    nat = me.list_national()
    t1, t2, t3 = st.tabs(["1 · Import", "2 · Map", "3 · Review & export"])
    with t1:
        import_tab()
    with t2:
        map_tab(me.list_national())
    with t3:
        review_tab(nat)
