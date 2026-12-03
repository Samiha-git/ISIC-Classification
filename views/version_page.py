"""Streamlit view: official ISIC Rev.4 / Rev.5 comparison and code explorer."""
import tempfile
from pathlib import Path
import plotly.express as px
import pandas as pd
import streamlit as st
from utils.i18n import tr
import config
from core import version_manager as vm
from utils.export_manager import to_csv_bytes, to_excel_bytes


def _code_explorer():
    st.subheader("Intelligent code explorer")
    st.caption("Search a section, division, group or class in either revision. The explorer expands higher-level codes to their descendant classes and follows the official UNSD correspondence links.")
    c1, c2, c3 = st.columns([1, 1, 1])
    revision = c1.selectbox("Starting revision", ["Rev.4", "Rev.5"], key="explore_revision")
    code = c2.text_input("ISIC code", placeholder="e.g. 6201 or J", key="explore_code").strip().upper()
    submitted = c3.button("Explore code", type="primary", width="stretch", key="explore_submit")
    if submitted:
        st.session_state.pop("explore_result_code", None)
        if not code:
            st.warning("Enter an ISIC code first.")
        elif not vm.code_exists(revision, code):
            st.error(f"Code {code} was not found in the installed {revision} structure. Check the code and revision.")
        else:
            st.session_state["explore_result_revision"] = revision
            st.session_state["explore_result_code"] = code

    selected_code = st.session_state.get("explore_result_code")
    selected_revision = st.session_state.get("explore_result_revision")
    if not selected_code or not selected_revision:
        return

    path = vm.get_hierarchy_path(selected_revision, selected_code)
    if path:
        st.markdown(f"**{tr('Hierarchy:')}** " + "  ›  ".join(f"{p['code']} — {p['title']}" for p in path))
        st.caption(f"{tr('Level:')} {tr(path[-1]['level'])} · {selected_revision}")

    result = vm.explore_code_correspondence(selected_revision, selected_code)
    if result.empty:
        st.info("No official correspondence rows were found for this code.")
        return

    n_source = result["Source_Code"].nunique()
    n_target = result["Target_Code"].nunique()
    k = st.columns(4)
    k[0].metric("Class-level links", len(result))
    k[1].metric("Classes in selected side", n_source)
    k[2].metric("Corresponding classes", n_target)
    k[3].metric("GSIM change labels", int(result["GSIM_Change_Type"].notna().sum()))

    counts = result["Relationship"].value_counts().rename_axis("Relationship").reset_index(name="Links")
    st.dataframe(counts, width="stretch", hide_index=True)
    st.dataframe(result, width="stretch", hide_index=True, height=360)
    has_gsim = result[result["GSIM_Change_Type"].notna()]
    if not has_gsim.empty:
        st.markdown(f"**{tr('Official GSIM change metadata')}**")
        st.dataframe(has_gsim[["Source_Code", "Source_Title", "Target_Code", "Target_Title",
                               "GSIM_Change_Type", "Official_Change_Description"]],
                     width="stretch", hide_index=True)
    d1, d2 = st.columns(2)
    d1.download_button("Download code analysis (CSV)", to_csv_bytes(result),
                       f"isic_{selected_revision.lower().replace('.', '')}_{selected_code}_analysis.csv", "text/csv")
    d2.download_button("Download code analysis (Excel)", to_excel_bytes(result, "Code analysis"),
                       f"isic_{selected_revision.lower().replace('.', '')}_{selected_code}_analysis.xlsx")


def render():
    st.subheader("ISIC Rev.4 vs Rev.5")
    with st.expander("Import the official Rev.4 → Rev.5 correspondence table"):
        st.caption("Install both official structures (Rev.4 and Rev.5) before importing the correspondence workbook.")
        up = st.file_uploader("UNSD correspondence workbook (Excel) or normalized CSV", type=["csv", "xlsx"], key="corr_up")
        if up and st.button("Import correspondence", type="primary"):
            tmp = Path(tempfile.mkdtemp()) / up.name
            tmp.write_bytes(up.getvalue())
            try:
                n = vm.import_correspondence(tmp, "Rev.4", "Rev.5")
                st.success(tr("{n} pairs imported.").format(n=n))
                st.rerun()
            except Exception as e:
                st.error(str(e))

    corr = vm.load_correspondence()
    if not corr.empty:
        st.caption("In the UNSD workbook, a blank GSIM change field means that no change is recorded for that correspondence row.")
        k = st.columns(4)
        k[0].metric("Official class-level links", len(corr))
        k[1].metric("Rev.4 classes covered", corr["from_code"].nunique())
        k[2].metric("Rev.5 classes covered", corr["to_code"].nunique())
        k[3].metric("Rows with GSIM change type", int(corr["change_type"].notna().sum()))
        prefix_issues = (
            corr["from_code_with_section"].notna() &
            ~corr.apply(lambda r: str(r["from_code_with_section"]).endswith(str(r["from_code"])), axis=1)
        ) | (
            corr["to_code_with_section"].notna() &
            ~corr.apply(lambda r: str(r["to_code_with_section"]).endswith(str(r["to_code"])), axis=1)
        )
        if prefix_issues.any():
            st.warning(
                f"{int(prefix_issues.sum())} source row(s) have a section-prefixed display code "
                "that does not end with the numeric class code. The original values are preserved; "
                "numeric class codes are used for matching."
            )
        with st.expander("Inspect the imported official correspondence source"):
            st.dataframe(corr, width="stretch", hide_index=True)

    if corr.empty:
        st.warning("No official correspondence table is installed. The comparison below can only compare matching codes and titles.")
    else:
        _code_explorer()

    st.subheader("Revision-wide comparison")
    level = st.selectbox("Level", ["class", "group", "division", "section"])
    try:
        df = vm.compare_revisions(level=level)
    except ValueError as e:
        st.warning(str(e))
        return
    basis = df["Basis"].iloc[0] if len(df) else ""
    official = basis.startswith("Official")
    msg = tr("Basis:") + " " + tr(basis) + "."
    if not official:
        msg += " " + tr("Import the official table for split / merged / discontinued detection.")
    (st.success if official else st.warning)(msg)
    cnt = df["Change_Type"].value_counts().reset_index()
    st.plotly_chart(px.bar(cnt, x="Change_Type", y="count", color_discrete_sequence=[config.COLORS["blue"]]),
                    width="stretch")
    sel = st.multiselect("Change type", sorted(df["Change_Type"].unique()))
    gsim_types = sorted(df["GSIM_Change_Type"].dropna().unique()) if "GSIM_Change_Type" in df else []
    gsim_sel = st.multiselect("Official GSIM change type", gsim_types)
    q = st.text_input("Search code or title", key="revision_search")
    v = df[df["Change_Type"].isin(sel)] if sel else df
    if gsim_sel:
        v = v[v["GSIM_Change_Type"].isin(gsim_sel)]
    if q:
        m = v.apply(lambda r: q.lower() in " ".join(str(x) for x in r).lower(), axis=1)
        v = v[m]
    st.caption(f"{len(v):,} rows displayed")
    st.dataframe(v, width="stretch", hide_index=True)
    changed = v[v["GSIM_Change_Type"].notna()] if "GSIM_Change_Type" in v.columns else pd.DataFrame()
    if not changed.empty:
        with st.expander("Official GSIM change explanations"):
            st.dataframe(changed[["Rev4_Code", "Rev4_Title", "Rev5_Code", "Rev5_Title",
                                  "GSIM_Change_Type", "Official_Change_Description"]],
                         width="stretch", hide_index=True)
    c = st.columns(2)
    c[0].download_button("Download filtered CSV", to_csv_bytes(v), "isic_rev4_vs_rev5.csv", "text/csv")
    c[1].download_button("Download filtered Excel", to_excel_bytes(v, "Comparison"), "isic_rev4_vs_rev5.xlsx")
