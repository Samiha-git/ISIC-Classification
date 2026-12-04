"""Quality indicators computed from stored results. Distinguishes machine proposals from
expert-approved classifications. No figure is invented: everything derives from stored records."""
from __future__ import annotations
import numpy as np
import pandas as pd
from core.validation_engine import CodeValidator, description_flags
from database.database import session_scope
from database.models import ClassificationResult, ValidationHistory

RES_COLS = ["id", "job_id", "business_id", "original_description", "isic_revision", "proposed_code",
            "candidate_rank", "similarity_score", "confidence_level", "validation_status", "validated_code"]
REC_COLS = ["job_id", "rec", "business_id", "original", "revision", "result_id", "confidence",
            "machine_code", "validated_code", "status"]


def results_frame(db_path=None) -> pd.DataFrame:
    with session_scope(db_path) as s:
        rows = [(r.id, r.job_id, r.business_id, r.original_description, r.isic_revision, r.proposed_code,
                 r.candidate_rank, r.similarity_score, r.confidence_level, r.validation_status, r.validated_code)
                for r in s.query(ClassificationResult).order_by(ClassificationResult.id)]
    return pd.DataFrame(rows, columns=RES_COLS)


def records(df: pd.DataFrame) -> pd.DataFrame:
    """One row per classified record (rank-1 row + its alternatives). Status: validated (an expert
    accepted or modified any candidate) | rejected (all candidates rejected) | unclassified | pending."""
    if df.empty:
        return pd.DataFrame(columns=REC_COLS)
    d = df.sort_values("id").copy()
    start = d.candidate_rank.isna() | d.candidate_rank.eq(1)
    d["rec"] = start.groupby(d.job_id).cumsum()
    d["is_val"] = d.validation_status.isin(["validated", "modified"])
    d["has_code"] = d.proposed_code.notna()
    d["is_rej"] = d.validation_status.eq("rejected") & d.has_code
    a = d.groupby(["job_id", "rec"]).agg(
        business_id=("business_id", "first"), original=("original_description", "first"),
        revision=("isic_revision", "first"), result_id=("id", "first"), confidence=("confidence_level", "first"),
        machine_code=("proposed_code", "first"), any_val=("is_val", "max"), has_code=("has_code", "max"),
        n_code=("has_code", "sum"), n_rej=("is_rej", "sum"))
    a["validated_code"] = d[d.is_val].groupby(["job_id", "rec"]).validated_code.first().reindex(a.index)
    a["status"] = np.select([a.any_val, ~a.has_code, a.n_rej == a.n_code], ["validated", "unclassified", "rejected"], "pending")
    a["machine_code"] = a.machine_code.where(a.has_code)
    return a.reset_index()[REC_COLS]


def candidates_for_record(result_id: int, db_path=None) -> pd.DataFrame:
    """Return all candidate proposals belonging to the source activity identified by result_id."""
    d = results_frame(db_path)
    cols = ["id", "candidate_rank", "isic_revision", "proposed_code", "similarity_score",
            "confidence_level", "validation_status", "validated_code", "rationale"]
    if d.empty or int(result_id) not in set(d.id.astype(int)):
        return pd.DataFrame(columns=cols)
    d = d.sort_values("id").copy()
    starts = d.candidate_rank.isna() | d.candidate_rank.eq(1)
    d["_record_no"] = starts.groupby(d.job_id).cumsum()
    target = d.loc[d.id.astype(int).eq(int(result_id))].iloc[0]
    group = d[(d.job_id == target.job_id) & (d._record_no == target._record_no)]
    return group.reindex(columns=cols).reset_index(drop=True)


def lookup(db_path=None) -> dict:
    from core import version_manager as vm
    out = {}
    for rev in vm.installed_revisions(db_path):
        c = vm.get_categories(rev, db_path=db_path)
        for code, title, sec in zip(c.code, c.title, c.section):
            out[(rev, code)] = (sec, code[:2] if code[:2].isdigit() else None, title)
    return out


def distribution(rec: pd.DataFrame, lk: dict, level: str = "section") -> pd.DataFrame:
    def key(rev, code):
        info = lk.get((rev, code))
        if not info:
            return "Unknown"
        return (info[0] if level == "section" else info[1]) or "—"
    rows = []
    for basis, col, mask in (("Machine proposal", "machine_code", rec.machine_code.notna()),
                             ("Expert-validated", "validated_code", rec.status.eq("validated") & rec.validated_code.notna())):
        sub = rec[mask]
        rows += [(key(r, c), basis) for r, c in zip(sub.revision, sub[col])]
    d = pd.DataFrame(rows, columns=["Key", "Basis"])
    return d.groupby(["Key", "Basis"]).size().reset_index(name="Count") if len(d) else pd.DataFrame(columns=["Key", "Basis", "Count"])


def kpis(rec: pd.DataFrame, validator: CodeValidator, mapping: dict | None = None) -> dict:
    total = len(rec)
    vc = rec.status.value_counts()
    invalid = 0
    for rev, m, v in zip(rec.revision, rec.machine_code, rec.validated_code):
        for c in (m, v):
            if isinstance(c, str) and validator.check(c, rev, "class"):
                invalid += 1
    amb = int(description_flags(rec.original.tolist()).Ambiguous.sum()) if total else 0
    classified = int(rec.machine_code.notna().sum())
    mp = mapping or {}
    return {
        "Total records processed": total,
        "Classified (machine proposal)": classified,
        "Expert-validated": int(vc.get("validated", 0)),
        "Unclassified": int(vc.get("unclassified", 0)),
        "Pending validation": int(vc.get("pending", 0)),
        "Rejected": int(vc.get("rejected", 0)),
        "Invalid codes": invalid,
        "Ambiguous descriptions": amb,
        "Classification coverage": f"{100 * classified / total:.1f}%" if total else "—",
        "Mapping coverage": (f"{100 * mp['mapped'] / mp['national_codes']:.1f}%"
                             if mp.get("national_codes") else "—"),
    }


def load_history(db_path=None) -> pd.DataFrame:
    with session_scope(db_path) as s:
        rows = [(h.at, h.object_type, h.object_id, h.action, h.old_value, h.new_value, h.expert, h.comment)
                for h in s.query(ValidationHistory).order_by(ValidationHistory.id.desc())]
    return pd.DataFrame(rows, columns=["At", "Object", "Object_ID", "Action", "Old", "New", "Expert", "Comment"])


def paginate_records(df: pd.DataFrame, page: int = 1, page_size: int = 1000):
    """Return a bounded page of records and its navigation metadata. Pages are 1-based."""
    if page_size < 1:
        raise ValueError("page_size must be >= 1")
    total = len(df)
    total_pages = max(1, (total + page_size - 1) // page_size)
    page = min(max(int(page), 1), total_pages)
    start = (page - 1) * page_size
    end = min(start + page_size, total)
    return df.iloc[start:end].copy(), {
        "page": page, "page_size": page_size, "total": total,
        "total_pages": total_pages, "start": start + 1 if total else 0, "end": end,
    }
