"""Persistence of jobs/results and traceable expert decisions."""
from __future__ import annotations
import json
import pandas as pd
from database.database import session_scope
from database.models import (ClassificationJob, ClassificationResult, IsicCategory, ValidationHistory)


def _none(v):
    return None if v is None or (isinstance(v, float) and v != v) else v


def record_job(df: pd.DataFrame, job_type: str, revision: str, language: str, params: dict,
               n_records: int, db_path=None) -> tuple[int, list[int]]:
    """Store a job and its result rows (output-schema DataFrame). Returns (job_id, result_ids)."""
    with session_scope(db_path) as s:
        job = ClassificationJob(job_type=job_type, isic_revision=revision, language=language,
                                parameters=json.dumps(params, default=str), n_records=n_records,
                                status="completed")
        s.add(job)
        s.flush()
        objs = []
        for r in df.to_dict("records"):
            objs.append(ClassificationResult(
                job_id=job.id, business_id=str(_none(r["Business_ID"]) or ""),
                original_description=r["Original_Activity_Description"],
                normalized_description=r["Normalized_Description"], isic_revision=revision,
                proposed_code=_none(r["Proposed_ISIC_Code"]),
                candidate_rank=None if _none(r["Candidate_Rank"]) is None else int(r["Candidate_Rank"]),
                similarity_score=_none(r["Similarity_Score"]), confidence_level=r["Confidence_Level"],
                rationale=r["Classification_Rationale"], validation_status=r["Validation_Status"]))
        s.add_all(objs)
        s.flush()
        return job.id, [o.id for o in objs]


def list_bulk_jobs(db_path=None) -> list[dict]:
    """Return saved bulk-classification jobs, newest first, for restoring the UI."""
    with session_scope(db_path) as s:
        jobs = (s.query(ClassificationJob)
                .filter(ClassificationJob.job_type == "bulk")
                .order_by(ClassificationJob.created_at.desc(), ClassificationJob.id.desc())
                .all())
        return [{
            "id": j.id,
            "created_at": j.created_at,
            "isic_revision": j.isic_revision,
            "language": j.language,
            "n_records": j.n_records,
            "status": j.status,
            "parameters": j.parameters,
        } for j in jobs]


def bulk_job_results(job_id: int, db_path=None) -> pd.DataFrame:
    """Rebuild a bulk output table from persisted rows, including current expert decisions."""
    from core.classification_engine import OUTPUT_COLUMNS

    with session_scope(db_path) as s:
        job = s.get(ClassificationJob, int(job_id))
        if job is None or job.job_type != "bulk":
            raise ValueError(f"Bulk classification job {job_id} was not found.")
        rows = (s.query(ClassificationResult)
                .filter(ClassificationResult.job_id == int(job_id))
                .order_by(ClassificationResult.id)
                .all())
        titles = {c.code: c.title for c in
                  s.query(IsicCategory).filter(IsicCategory.revision == job.isic_revision).all()}
        data = [{
            "Business_ID": r.business_id,
            "Original_Activity_Description": r.original_description,
            "Normalized_Description": r.normalized_description,
            "ISIC_Version": r.isic_revision,
            "Proposed_ISIC_Code": r.proposed_code,
            "ISIC_Class_Title": titles.get(r.proposed_code),
            "Candidate_Rank": r.candidate_rank,
            "Similarity_Score": r.similarity_score,
            "Confidence_Level": r.confidence_level,
            "Classification_Rationale": r.rationale,
            "Validation_Status": r.validation_status,
            "Validated_ISIC_Code": r.validated_code,
        } for r in rows]
    return pd.DataFrame(data, columns=OUTPUT_COLUMNS)


def record_decision(result_id: int, action: str, new_code: str | None = None, expert: str = "",
                    comment: str = "", db_path=None) -> str:
    """Accept / modify / reject a proposal; writes validation_history. Returns new status."""
    from core import version_manager as vm
    if action not in ("accept", "modify", "reject"):
        raise ValueError("action must be accept, modify or reject")
    with session_scope(db_path) as s:
        r = s.get(ClassificationResult, result_id)
        if r is None:
            raise ValueError("Unknown result id")
        old = r.validated_code or r.proposed_code
        if action == "accept":
            if not r.proposed_code:
                raise ValueError("Nothing to accept: no proposed code.")
            r.validation_status, r.validated_code, new = "validated", r.proposed_code, r.proposed_code
        elif action == "modify":
            new_code = (new_code or "").strip().replace(".", "")
            if not vm.code_exists(r.isic_revision, new_code, db_path=db_path, expected_level="class"):
                raise ValueError(f"Code '{new_code}' is not a valid ISIC {r.isic_revision} class.")
            r.validation_status, r.validated_code, new = "modified", new_code, new_code
        else:
            r.validation_status, r.validated_code, new = "rejected", None, None
        s.add(ValidationHistory(object_type="classification", object_id=result_id, action=action,
                                old_value=old, new_value=new, expert=expert, comment=comment))
        return r.validation_status


def record_candidate_decision(result_id: int, action: str, expert: str = "",
                              comment: str = "", db_path=None) -> str:
    """Decide one candidate: reject only it, or accept it and mark its siblings not_selected."""
    if action not in ("accept", "reject"):
        raise ValueError("Candidate action must be accept or reject")
    with session_scope(db_path) as s:
        chosen = s.get(ClassificationResult, int(result_id))
        if chosen is None:
            raise ValueError("Unknown result id")
        if not chosen.proposed_code:
            raise ValueError("This candidate has no proposed ISIC code.")

        rows = (s.query(ClassificationResult)
                .filter(ClassificationResult.job_id == chosen.job_id)
                .order_by(ClassificationResult.id).all())
        groups, current = [], []
        for row in rows:
            if row.candidate_rank is None or row.candidate_rank == 1:
                if current:
                    groups.append(current)
                current = [row]
            elif current:
                current.append(row)
        if current:
            groups.append(current)
        group = next((g for g in groups if any(r.id == chosen.id for r in g)), [chosen])

        old = chosen.validated_code or chosen.proposed_code
        if action == "reject":
            chosen.validation_status, chosen.validated_code = "rejected", None
            s.add(ValidationHistory(object_type="classification", object_id=chosen.id, action="reject",
                                    old_value=old, new_value=None, expert=expert, comment=comment))
        else:
            chosen.validation_status, chosen.validated_code = "validated", chosen.proposed_code
            s.add(ValidationHistory(object_type="classification", object_id=chosen.id, action="accept",
                                    old_value=old, new_value=chosen.proposed_code, expert=expert, comment=comment))
            for sibling in group:
                if sibling.id == chosen.id or not sibling.proposed_code:
                    continue
                sibling_old = sibling.validated_code or sibling.proposed_code
                if sibling.validation_status != "not_selected":
                    sibling.validation_status, sibling.validated_code = "not_selected", None
                    s.add(ValidationHistory(object_type="classification", object_id=sibling.id, action="not_selected",
                                            old_value=sibling_old, new_value=None, expert=expert,
                                            comment=comment or "Another candidate was accepted for this activity."))
        return chosen.validation_status


def dashboard_stats(db_path=None) -> dict:
    """Real counts computed from stored results (one record = rank-1 row with its alternatives)."""
    from core import quality
    rec = quality.records(quality.results_frame(db_path))
    return {"processed": len(rec), "classified": int(rec.machine_code.notna().sum()),
            "pending": int((rec.status == "pending").sum()), "validated": int((rec.status == "validated").sum())}


def record_bulk_decision(result_ids: list[int], action: str, expert: str = "", comment: str = "",
                         db_path=None) -> int:
    """Accept/reject selected source records; rejection covers every candidate alternative.

    The UI passes the rank-1 result ID for each source record. Candidate rows are contiguous
    within a job and start at rank 1 (or a null rank for an unclassified record).
    Returns the number of source records processed, not the number of candidate rows.
    """
    if action not in ("accept", "reject"):
        raise ValueError("Bulk action must be accept or reject")
    n = 0
    with session_scope(db_path) as s:
        selected = [s.get(ClassificationResult, int(rid)) for rid in dict.fromkeys(result_ids)]
        selected = [r for r in selected if r is not None and r.proposed_code]
        by_job = {}
        for r in selected:
            by_job.setdefault(r.job_id, []).append(r.id)

        for job_id, selected_ids in by_job.items():
            rows = (s.query(ClassificationResult).filter(ClassificationResult.job_id == job_id)
                    .order_by(ClassificationResult.id).all())
            groups = []
            current = []
            for row in rows:
                if row.candidate_rank is None or row.candidate_rank == 1:
                    if current:
                        groups.append(current)
                    current = [row]
                elif current:
                    current.append(row)
            if current:
                groups.append(current)

            for group in groups:
                if group[0].id not in selected_ids:
                    continue
                if action == "accept":
                    chosen = group[0]
                    old = chosen.validated_code or chosen.proposed_code
                    chosen.validation_status, chosen.validated_code = "validated", chosen.proposed_code
                    s.add(ValidationHistory(object_type="classification", object_id=chosen.id, action="accept",
                                            old_value=old, new_value=chosen.proposed_code, expert=expert, comment=comment))
                    for sibling in group[1:]:
                        if not sibling.proposed_code or sibling.validation_status == "not_selected":
                            continue
                        sibling_old = sibling.validated_code or sibling.proposed_code
                        sibling.validation_status, sibling.validated_code = "not_selected", None
                        s.add(ValidationHistory(object_type="classification", object_id=sibling.id, action="not_selected",
                                                old_value=sibling_old, new_value=None, expert=expert,
                                                comment=comment or "Rank-1 candidate accepted in bulk review."))
                else:
                    for row in group:
                        if not row.proposed_code:
                            continue
                        old = row.validated_code or row.proposed_code
                        row.validation_status, row.validated_code = "rejected", None
                        s.add(ValidationHistory(object_type="classification", object_id=row.id, action="reject",
                                                old_value=old, new_value=None, expert=expert, comment=comment))
                n += 1
    return n


def record_mapping_decision(mapping_id: int, action: str, new_code: str | None = None,
                            mapping_type: str | None = None, expert: str = "", comment: str = "",
                            db_path=None) -> str:
    """Accept / modify / reject a mapping proposal; writes validation_history."""
    from core import version_manager as vm
    from core.mapping_engine import MAPPING_TYPES
    from database.models import MappingResult
    if action not in ("accept", "modify", "reject"):
        raise ValueError("action must be accept, modify or reject")
    with session_scope(db_path) as s:
        m = s.get(MappingResult, mapping_id)
        if m is None:
            raise ValueError("Unknown mapping id")
        old = m.isic_code
        if action == "accept":
            if not m.isic_code:
                raise ValueError("Nothing to accept: no proposed ISIC code.")
            m.validation_status, new = "validated", m.isic_code
        elif action == "modify":
            new_code = (new_code or "").strip().replace(".", "")
            if not vm.code_exists(m.isic_revision, new_code, db_path=db_path, expected_level="class"):
                raise ValueError(f"Code '{new_code}' is not a valid ISIC {m.isic_revision} class.")
            if mapping_type:
                if mapping_type not in MAPPING_TYPES:
                    raise ValueError("Unknown mapping type")
                m.mapping_type = mapping_type
            m.isic_code, m.validation_status, new = new_code, "modified", new_code
        else:
            m.validation_status, new = "rejected", None
        if comment:
            m.expert_comments = comment
        s.add(ValidationHistory(object_type="mapping", object_id=mapping_id, action=action,
                                old_value=old, new_value=new, expert=expert, comment=comment))
        return m.validation_status
