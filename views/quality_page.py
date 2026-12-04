"""Streamlit views for Module 3: validation (dataset checks + expert review) and quality dashboard."""
import json
import pandas as pd
import plotly.express as px
import streamlit as st
from utils.i18n import tr
import config
from core import mapping_engine as me
from core import quality
from core import version_manager as vm
from core.classification_engine import ClassificationEngine
from core.validation_engine import CodeValidator, validate_dataset
from utils import audit_logger as audit
from utils.export_manager import to_csv_bytes, to_excel_bytes, to_excel_multi
from utils.file_handler import read_dataset

C = config.COLORS
STATUS_COLORS = {"validated": C["turquoise"], "pending": C["orange"], "unclassified": C["muted"],
                 "rejected": "#C0392B"}
BASIS_COLORS = {"Machine proposal": C["blue"], "Expert-validated": C["turquoise"]}


def status_chart(rec):
    d = rec.status.value_counts().reset_index()
    return px.bar(d, x="status", y="count", color="status", color_discrete_map=STATUS_COLORS)


def dist_chart(rec, lk, level, top=20):
    d = quality.distribution(rec, lk, level)
    if d.empty:
        return None
    keep = d.groupby("Key")["Count"].sum().nlargest(top).index
    return px.bar(d[d.Key.isin(keep)], x="Key", y="Count", color="Basis", barmode="group",
                  color_discrete_map=BASIS_COLORS)


def render_quality():
    st.subheader("Data Quality & Reports")

    # Use the same persisted Bulk Job inventory as Classification and Validation.
    jobs = audit.list_bulk_jobs()
    if not jobs:
        st.info("No saved bulk classification is available yet. Run a Bulk Classification first.")
        return

    labels = {}
    for job in jobs:
        created = job["created_at"].strftime("%Y-%m-%d %H:%M") if job["created_at"] else "Date unavailable"
        try:
            params = json.loads(job["parameters"] or "{}")
        except (TypeError, ValueError):
            params = {}
        filename = params.get("file", "Bulk file")
        labels[job["id"]] = (
            f"#{job['id']} · {created} · ISIC {job['isic_revision']} · "
            f"{filename} · {job['n_records']} records"
        )

    job_ids = [job["id"] for job in jobs]
    if st.session_state.get("dq_selected_job") not in job_ids:
        st.session_state["dq_selected_job"] = job_ids[0]
    selected_job = st.selectbox(
        "Select Bulk Classification Job",
        job_ids,
        format_func=lambda job_id: labels.get(job_id, f"Job #{job_id}"),
        key="dq_selected_job",
    )

    all_results = quality.results_frame()
    job_results = all_results[all_results.job_id.eq(selected_job)].copy()
    rec = quality.records(job_results)
    selected_meta = next(job for job in jobs if job["id"] == selected_job)
    st.caption(
        f"Selected job #{selected_job} · ISIC {selected_meta['isic_revision']} · "
        f"{len(rec):,} activities from {selected_meta['n_records']:,} source records."
    )
    if rec.empty:
        st.info("No classification results are stored for this Bulk Job.")
        return

    validator, lk = CodeValidator.from_db(), quality.lookup()
    # Mapping coverage is intentionally excluded here: mapping jobs are independent
    # workflows and must not be mixed into the selected classification Bulk Job.
    k = quality.kpis(rec, validator, mapping={})
    ordered_results = job_results.sort_values("id").copy()
    starts = ordered_results.candidate_rank.isna() | ordered_results.candidate_rank.eq(1)
    ordered_results["_activity_no"] = starts.cumsum()
    candidate_counts = ordered_results.groupby("_activity_no").size()
    k["Average candidates per activity"] = (
        f"{candidate_counts.mean():.2f}" if not candidate_counts.empty else "—"
    )
    k["Records with multiple candidates"] = int((candidate_counts > 1).sum())
    items = list(k.items())
    for row in (items[:5], items[5:]):
        cols = st.columns(5)
        for col, (name, val) in zip(cols, row):
            col.metric(name, val)
    st.caption("Machine proposals are suggestions; only 'Expert-validated' counts as approved.")
    c1, c2 = st.columns(2)
    c1.markdown("**Validation status**")
    c1.plotly_chart(status_chart(rec), width="stretch")
    conf = rec.confidence.value_counts().reset_index()
    c2.markdown("**Confidence of machine proposals**")
    c2.plotly_chart(px.bar(conf, x="confidence", y="count", color_discrete_sequence=[C["blue"]]), width="stretch")
    for level, label in (("section", "Distribution by ISIC section"), ("division", "Distribution by division (top 20)")):
        fig = dist_chart(rec, lk, level)
        st.markdown(tr(f"**{label}**"))
        st.plotly_chart(fig, width="stretch") if fig else st.caption("No data.")
    out = rec.copy()
    out["machine_title"] = [lk.get((r, c), (None, None, None))[2] for r, c in zip(out.revision, out.machine_code)]
    # Include only audit events belonging to this Job's classification result IDs.
    result_ids = set(job_results.id.astype(int).tolist())
    history = quality.load_history()
    if not history.empty:
        history = history[
            history.Object.eq("classification")
            & pd.to_numeric(history.Object_ID, errors="coerce").isin(result_ids)
        ].copy()
    candidate_report = job_results.copy()
    candidate_report["Proposed_title"] = [
        lk.get((rev, code), (None, None, ""))[2]
        for rev, code in zip(candidate_report.isic_revision, candidate_report.proposed_code)
    ]
    sheets = {"Summary": pd.DataFrame(list(k.items()), columns=["Indicator", "Value"]),
              "By_Section": quality.distribution(rec, lk, "section"),
              "By_Division": quality.distribution(rec, lk, "division"),
              "Records": out, "Candidates": candidate_report, "Audit_Trail": history}
    st.download_button(
        "Download quality report (Excel)",
        to_excel_multi(sheets),
        f"isic_quality_report_job_{selected_job}.xlsx",
    )


def _dataset_tab():
    up = st.file_uploader("Dataset to validate (Excel / CSV)", type=["csv", "xlsx", "xls"], key="val_up")
    if not up:
        return
    try:
        df = read_dataset(up)
    except Exception as e:
        st.error(str(e))
        return
    st.dataframe(df.head(10), width="stretch")
    none = "(no code column)"
    c = st.columns(4)
    idc = c[0].selectbox("Business ID", df.columns, key="v_id")
    dc = c[1].selectbox("Description", df.columns, index=min(1, len(df.columns) - 1), key="v_d")
    cc = c[2].selectbox("ISIC code", [none] + list(df.columns), key="v_c")
    rev = c[3].selectbox("ISIC revision", config.SUPPORTED_REVISIONS, key="v_rev")
    cross = st.checkbox("Compare each code with the engine's top candidates (slower, heuristic)", False)
    if st.button("Validate", type="primary"):
        inst = vm.installed_revisions()
        if cc != none and rev not in inst:
            st.warning(tr("ISIC {rev} reference data is not installed: code validation is impossible.").format(rev=rev))
            return
        eng = ClassificationEngine.from_db(rev) if cross and cc != none else None
        res, summ = validate_dataset(df, idc, dc, None if cc == none else cc, rev, CodeValidator.from_db(), engine=eng)
        st.session_state["val"] = (res, summ)
        st.session_state["val_page"] = 1
    if "val" in st.session_state:
        res, summ = st.session_state["val"]
        cols = st.columns(5)
        for i, (name, val) in enumerate(summ.items()):
            cols[i % 5].metric(name, "—" if val is None else val)
        only = st.checkbox("Show only records needing expert review", True, key="val_only_review")
        displayed = res[res.Needs_Expert_Review].copy() if only else res.copy()

        # Paginate the displayed validation table without truncating the underlying result.
        pc = st.columns([2, 1, 2, 1])
        page_size = pc[0].selectbox("Rows per page", [100, 250, 500, 1000], index=3, key="val_page_size")
        total_pages = max(1, (len(displayed) + int(page_size) - 1) // int(page_size))
        page = min(max(int(st.session_state.get("val_page", 1)), 1), total_pages)
        st.session_state["val_page"] = page
        if pc[1].button("← Previous", disabled=page <= 1, key="val_prev"):
            st.session_state["val_page"] = page - 1
            st.rerun()
        pc[2].markdown(f"**Page {page} / {total_pages}**")
        if pc[3].button("Next →", disabled=page >= total_pages, key="val_next"):
            st.session_state["val_page"] = page + 1
            st.rerun()

        start = (page - 1) * int(page_size)
        end = min(start + int(page_size), len(displayed))
        st.caption(f"Showing records {start + 1 if len(displayed) else 0:,}–{end:,} of {len(displayed):,} displayed records ({len(res):,} total validated records).")
        st.dataframe(displayed.iloc[start:end], width="stretch", hide_index=True)
        d = st.columns(2)
        d[0].download_button("Download CSV", to_csv_bytes(res), "validation_results.csv", "text/csv")
        d[1].download_button("Download report (Excel)", to_excel_multi(
            {"Summary": pd.DataFrame(list(summ.items()), columns=["Indicator", "Value"]), "Records": res}),
            "validation_report.xlsx")


def _review_tab():
    # Validation is scoped to one persisted Bulk job at a time, using the same
    # job inventory and identifiers as ISIC Classification -> Bulk.
    jobs = audit.list_bulk_jobs()
    if not jobs:
        st.info("No saved bulk classification is available for expert review.")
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
    if st.session_state.get("rq_selected_job") not in job_ids:
        st.session_state["rq_selected_job"] = job_ids[0]
    selected_job = st.selectbox(
        "Select Bulk Classification Job", job_ids,
        format_func=lambda job_id: labels.get(job_id, f"Job #{job_id}"),
        key="rq_selected_job",
    )

    rec = quality.records(quality.results_frame())
    rec = rec[rec.job_id.eq(selected_job)].copy()
    pend = rec[rec.status.eq("pending") & rec.machine_code.notna()]
    st.caption(f"Selected job #{selected_job} · {len(rec):,} activities · "
               f"{len(pend):,} pending activities. Decisions are saved independently for each job.")
    if pend.empty:
        st.info("No pending proposals for the selected Bulk job.")
    else:
        lk = quality.lookup()
        c = st.columns(2)
        conf = c[0].multiselect("Confidence", ["High", "Medium", "Low"], ["Medium", "Low"], key=f"rq_confidence_{selected_job}")
        page_size = c[1].selectbox("Rows per page", [100, 250, 500, 1000], index=3, key=f"rq_page_size_{selected_job}")
        filtered = pend[pend.confidence.isin(conf)].copy()
        if filtered.empty:
            st.info("No pending proposals in this job match the selected confidence filters.")
            with st.expander("Audit trail"):
                h = quality.load_history()
                st.dataframe(h, width="stretch", hide_index=True)
                if len(h):
                    st.download_button("Download audit trail", to_csv_bytes(h), "audit_trail.csv", "text/csv")
            return
        total_pages = max(1, (len(filtered) + int(page_size) - 1) // int(page_size))
        page_key = f"rq_page_{selected_job}"
        saved_page = min(max(int(st.session_state.get(page_key, 1)), 1), total_pages)
        st.session_state[page_key] = saved_page

        # Use button-driven navigation only. A keyed selectbox can retain a stale value
        # across reruns and overwrite the page index changed by Previous / Next.
        nav = st.columns([1, 2, 1])
        if nav[0].button("← Previous", disabled=saved_page <= 1, key="rq_prev"):
            st.session_state[page_key] = saved_page - 1
            st.rerun()
        nav[1].markdown(f"**Page {saved_page} / {total_pages}**")
        if nav[2].button("Next →", disabled=saved_page >= total_pages, key="rq_next"):
            st.session_state[page_key] = saved_page + 1
            st.rerun()

        selected_page = saved_page
        v, meta = quality.paginate_records(filtered, selected_page, int(page_size))
        st.caption(
            f"Showing records {meta['start']:,}–{meta['end']:,} of {meta['total']:,} pending records "
            f"({len(pend):,} pending before confidence filter)."
        )
        v["Proposed_title"] = [lk.get((r, c_), (None, None, ""))[2] for r, c_ in zip(v.revision, v.machine_code)]
        allsel = st.checkbox("Select all on this page", key=f"rq_all_{selected_job}_{selected_page}_{page_size}_{len(filtered)}")
        view = v[["result_id", "business_id", "original", "machine_code", "Proposed_title", "confidence"]].copy()
        view.insert(0, "Select", allsel)
        ed = st.data_editor(
            view, hide_index=True, width="stretch",
            key=f"rq_editor_{selected_job}_{selected_page}_{page_size}_{len(v)}_{int(v.result_id.iloc[0])}_{int(v.result_id.iloc[-1])}",
            disabled=[col for col in view.columns if col != "Select"],
        )
        ids = ed.loc[ed.Select, "result_id"].astype(int).tolist()
        expert = st.text_input("Expert", key="rq_exp")
        comment = st.text_input("Comment", key="rq_com")
        b = st.columns(2)
        if b[0].button(f"Accept selected ({len(ids)})", key="rq_accept") and ids:
            n = audit.record_bulk_decision(ids, "accept", expert, comment)
            st.success(tr("{n} decision(s) recorded.").format(n=n))
            st.rerun()
        if b[1].button(f"Reject selected ({len(ids)})", key="rq_reject") and ids:
            n = audit.record_bulk_decision(ids, "reject", expert, comment)
            st.success(tr("{n} decision(s) recorded.").format(n=n))
            st.rerun()
        st.caption("Bulk rejection applies to every candidate of each selected activity. Use the candidate review below for an individual decision.")

        # Candidate-level review: one activity is selected, then its alternatives are decided independently.
        options = {int(row.result_id): f"{row.business_id} — {str(row.original)[:90]}"
                   for row in v.itertuples() if pd.notna(row.result_id)}
        if options:
            chosen_record_id = st.selectbox(
                "Activity for candidate-level review", list(options),
                format_func=lambda rid: options[rid], key=f"rq_candidate_record_{selected_job}_{selected_page}")
            candidates = quality.candidates_for_record(chosen_record_id)
            if not candidates.empty:
                candidates = candidates.copy()
                candidates["Candidate"] = candidates.candidate_rank.fillna(1).astype(int)
                candidates["Proposed_title"] = [
                    lk.get((rev, code), (None, None, ""))[2]
                    for rev, code in zip(candidates.isic_revision, candidates.proposed_code)
                ]
                candidates["Status"] = candidates.validation_status.fillna("suggested")
                st.dataframe(candidates[["id", "Candidate", "proposed_code", "Proposed_title",
                                         "similarity_score", "confidence_level", "Status", "validated_code"]],
                             width="stretch", hide_index=True)
                candidate_ids = candidates.id.astype(int).tolist()
                candidate_choice = st.selectbox(
                    "Candidate to decide", candidate_ids,
                    format_func=lambda rid: (
                        f"Candidate {int(candidates.loc[candidates.id.eq(rid), 'candidate_rank'].fillna(1).iloc[0])} — "
                        f"{candidates.loc[candidates.id.eq(rid), 'proposed_code'].iloc[0]}"),
                    key=f"rq_candidate_choice_{chosen_record_id}")
                ca = st.columns(2)
                if ca[0].button("Accept this candidate", key=f"rq_candidate_accept_{chosen_record_id}"):
                    audit.record_candidate_decision(candidate_choice, "accept", expert, comment)
                    st.success("Candidate accepted; other candidates marked Not selected.")
                    st.rerun()
                if ca[1].button("Reject this candidate", key=f"rq_candidate_reject_{chosen_record_id}"):
                    audit.record_candidate_decision(candidate_choice, "reject", expert, comment)
                    st.success("Only the selected candidate was rejected; other candidates remain unchanged.")
                    st.rerun()
        st.caption("For a corrected code, use Modify on the individual classification page.")
    with st.expander("Audit trail"):
        h = quality.load_history()
        st.dataframe(h, width="stretch", hide_index=True)
        if len(h):
            st.download_button("Download audit trail", to_csv_bytes(h), "audit_trail.csv", "text/csv")


def render_validation():
    st.subheader("Classification Validation")
    t1, t2 = st.tabs(["Validate a dataset", "Expert review queue"])
    with t1:
        _dataset_tab()
    with t2:
        _review_tab()
