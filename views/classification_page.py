"""Streamlit view for Module 1 (individual + bulk). Logic lives in core/."""
import json
import pandas as pd
import streamlit as st
from utils.i18n import tr
import config
from core import version_manager as vm
from core.classification_engine import OUTPUT_COLUMNS, ClassificationEngine, classify_dataframe
from utils import audit_logger as audit
from views._semantic import semantic_toggle
from utils.export_manager import to_csv_bytes, to_excel_bytes
from utils.file_handler import read_dataset

LANGS = {"English": "en", "Français": "fr", "العربية": "ar"}
BADGE = {"High": "🟢", "Medium": "🟠", "Low": "🔴", "Inconclusive": "⚪"}


@st.cache_resource(show_spinner="Loading reference…")
def get_engine(rev: str, reference_signature: str, sem: bool):
    # The signature includes source hashes, not merely row counts: replacing a
    # reference with a same-sized file must never reuse a stale classifier.
    return ClassificationEngine.from_db(rev, semantic="auto" if sem else "off")


def _engine(rev):
    inst = vm.installed_revisions()
    if rev not in inst:
        st.warning(tr("ISIC {rev} reference data is not installed. Import it in **Reference Data** first.").format(rev=rev))
        return None
    sources = vm.list_sources()
    relevant = sources[sources["revision"].eq(rev)] if not sources.empty else sources
    signature = "|".join(sorted(relevant.get("sha256", pd.Series(dtype=str)).fillna("").astype(str)))
    signature += f"|categories:{inst[rev]}|notes:{vm.notes_count(rev)}"
    return get_engine(rev, signature, bool(st.session_state.get("use_sem")))


def individual():
    c1, c2, c3 = st.columns(3)
    rev = c1.selectbox("ISIC revision", config.SUPPORTED_REVISIONS, key="i_rev")
    lang = c2.selectbox("Input language", list(LANGS), key="i_lang")
    top_k = c3.slider("Candidates", 1, 5, 3)
    text = st.text_area("Economic activity description", height=90)
    if st.button("Classify", type="primary") and text.strip():
        eng = _engine(rev)
        if eng:
            out = eng.classify(text, LANGS[lang], top_k)
            df1 = classify_dataframe(eng, pd.DataFrame({"id": ["individual"], "d": [text]}),
                                     "id", "d", LANGS[lang], top_k)
            rows = audit.record_job(df1, "individual", rev, LANGS[lang], {"top_k": top_k}, 1)
            st.session_state["indiv"] = (out, rows[1])
    if "indiv" in st.session_state:
        out, ids = st.session_state["indiv"]
        st.caption(tr("Normalized: `{x}`").format(x=out.normalized))
        if out.status != "candidates":
            st.warning(out.message)
            return
        st.info("Machine-generated suggestions. Not official until validated by an expert.")
        for c, rid in zip(out.candidates, ids):
            with st.expander(tr("{badge} #{rank} · {code} — {title} · score {score} · {conf}").format(
                 badge=BADGE[c.confidence], rank=c.rank, code=c.code, title=c.title, score=f"{c.score:.2f}", conf=tr(c.confidence)),
                             expanded=c.rank == 1):
                st.write(tr("**Level:** {level} · **Section:** {section} · **Division:** {division} · **Group:** {group}").format(
                    level=c.level, section=c.section or "—", division=c.division, group=c.group))
                st.write(tr("**Rationale:** {r}").format(r=c.rationale))
                for k in ("explanatory", "includes", "excludes"):
                    if c.notes.get(k):
                        st.write(f"**{tr(k.capitalize())}:** " + " | ".join(c.notes[k]))
                if not c.notes:
                    st.caption("No explanatory notes installed for this category.")
                expert = st.text_input("Expert", key=f"e{rid}")
                new = st.text_input("Corrected code (for Modify)", key=f"n{rid}")
                a, m, r = st.columns(3)
                for col, act, lab in ((a, "accept", "Accept"), (m, "modify", "Modify"), (r, "reject", "Reject")):
                    if col.button(lab, key=f"{act}{rid}"):
                        try:
                            st.success(tr("Recorded: {s}").format(s=audit.record_decision(rid, act, new, expert)))
                        except ValueError as e:
                            st.error(str(e))


def bulk():
    st.markdown("#### Run a new bulk classification")
    up = st.file_uploader("Excel or CSV file", type=["csv", "xlsx", "xls"], key="bulk_upload")
    if up is not None:
        try:
            df = read_dataset(up)
        except Exception as e:
            st.error(str(e))
            df = None
        if df is not None:
            st.dataframe(df.head(20), width="stretch")
            if len(df.columns) == 0:
                st.warning("The uploaded file has no columns to classify.")
            else:
                c = st.columns(4)
                id_col = c[0].selectbox("Business identifier", df.columns)
                desc_col = c[1].selectbox("Activity description", df.columns,
                                          index=min(1, len(df.columns) - 1))
                rev = c[2].selectbox("ISIC revision", config.SUPPORTED_REVISIONS, key="b_rev")
                lang = c[3].selectbox("Language", list(LANGS), key="b_lang")
                top_k = st.slider("Candidates per record", 1, 5, 3, key="b_k")
                min_s = st.slider("Minimum similarity (below = inconclusive)", 0.1, 0.9, 0.25, 0.05)
                if st.button("Run classification", type="primary", key="run_bulk_classification"):
                    eng = _engine(rev)
                    if eng:
                        bar = st.progress(0.0)
                        res = classify_dataframe(eng, df, id_col, desc_col, LANGS[lang],
                                                 top_k, min_s, bar.progress)
                        job_id, _ = audit.record_job(
                            res, "bulk", rev, LANGS[lang],
                            {"top_k": top_k, "min_score": min_s, "file": up.name}, len(df))
                        st.session_state["bulk_saved_job"] = job_id
                        bar.progress(1.0)
                        st.success(f"Bulk classification saved (job #{job_id}).")

    # Results are reloaded from the database on every visit/rerun. They are not
    # dependent on the uploaded file or the transient Streamlit session state.
    jobs = audit.list_bulk_jobs()
    if not jobs:
        st.info("No saved bulk classification is available yet. Upload a file above to start.")
        return

    labels = {}
    for job in jobs:
        created = job["created_at"].strftime("%Y-%m-%d %H:%M") if job["created_at"] else "Date unavailable"
        try:
            params = json.loads(job["parameters"] or "{}")
        except (TypeError, ValueError):
            params = {}
        filename = params.get("file", "Bulk file")
        labels[job["id"]] = (f"#{job['id']} · {created} · ISIC {job['isic_revision']} · "
                             f"{filename} · {job['n_records']} records")

    job_ids = [job["id"] for job in jobs]
    if st.session_state.get("bulk_saved_job") not in job_ids:
        st.session_state["bulk_saved_job"] = job_ids[0]
    selected_job = st.selectbox(
        "Saved bulk classifications", job_ids,
        format_func=lambda job_id: labels.get(job_id, f"Job #{job_id}"),
        key="bulk_saved_job")
    selected_meta = next(job for job in jobs if job["id"] == selected_job)
    res = audit.bulk_job_results(selected_job)
    st.markdown("#### Classification results")
    st.caption(f"Saved job #{selected_job} · ISIC {selected_meta['isic_revision']} · "
               f"{selected_meta['n_records']} source records. Expert decisions are refreshed from the database.")
    if res.empty:
        st.warning("This saved bulk job has no result rows.")
        return

    top = res[(res["Candidate_Rank"] == 1) | res["Candidate_Rank"].isna()]
    m = st.columns(3)
    m[0].metric("Records", len(top))
    m[1].metric("With a proposal", int(top["Proposed_ISIC_Code"].notna().sum()))
    m[2].metric("Inconclusive", int(top["Proposed_ISIC_Code"].isna().sum()))
    st.dataframe(res, width="stretch", hide_index=True)
    d1, d2 = st.columns(2)
    d1.download_button("Download CSV", to_csv_bytes(res),
                       f"isic_classification_job_{selected_job}.csv", "text/csv")
    d2.download_button("Download Excel", to_excel_bytes(res),
                       f"isic_classification_job_{selected_job}.xlsx")
    st.caption("Bulk results are suggestions (status 'suggested'). Review them in Classification Validation → Expert review queue.")


def render():
    st.subheader("ISIC Classification Assistant")
    semantic_toggle()
    t1, t2 = st.tabs(["Individual", "Bulk"])
    with t1:
        individual()
    with t2:
        bulk()
