"""Safe, explicit data-retention operations and SQLite backups."""
from __future__ import annotations
from datetime import datetime
from pathlib import Path
import sqlite3
import pandas as pd
from sqlalchemy import func
from database.database import session_scope
from database.models import (ClassificationJob, ClassificationResult, Classification,
                              MappingResult, NationalCategory, ValidationHistory)


def jobs_frame(db_path=None) -> pd.DataFrame:
    with session_scope(db_path) as s:
        rows = [(j.id, j.created_at, j.job_type, j.isic_revision, j.n_records, j.status,
                 s.query(func.count(ClassificationResult.id)).filter_by(job_id=j.id).scalar())
                for j in s.query(ClassificationJob).order_by(ClassificationJob.id.desc())]
    return pd.DataFrame(rows, columns=["job_id", "created_at", "type", "revision", "records", "status", "stored_rows"])


def delete_job(job_id: int, db_path=None) -> int:
    """Delete one processing job and its result rows in a single transaction.
    ValidationHistory is intentionally retained as an audit trail.
    """
    with session_scope(db_path) as s:
        job = s.get(ClassificationJob, int(job_id))
        if job is None:
            raise ValueError(f"Processing job {job_id} does not exist.")
        n = s.query(ClassificationResult).filter_by(job_id=job.id).delete(synchronize_session=False)
        s.delete(job)
    return n


def mapping_inventory(db_path=None) -> pd.DataFrame:
    with session_scope(db_path) as s:
        rows = (s.query(MappingResult.classification_id, Classification.name, Classification.version,
                        MappingResult.isic_revision, func.count(MappingResult.id),
                        func.sum(MappingResult.validation_status.in_(["validated", "modified", "official"])))
                .join(Classification, Classification.id == MappingResult.classification_id)
                .group_by(MappingResult.classification_id, Classification.name, Classification.version,
                          MappingResult.isic_revision).all())
    return pd.DataFrame(rows, columns=["classification_id", "classification", "version", "revision", "rows", "decided"])


def delete_undecided_mappings(classification_id: int, revision: str, db_path=None) -> int:
    with session_scope(db_path) as s:
        n = (s.query(MappingResult).filter_by(classification_id=int(classification_id), isic_revision=revision)
             .filter(~MappingResult.validation_status.in_(["validated", "modified", "rejected", "official"]))
             .delete(synchronize_session=False))
    return n


def backup_database(db_path, destination) -> Path:
    """Create a consistent SQLite snapshot using the online backup API."""
    src, dst = Path(db_path), Path(destination)
    if not src.exists():
        raise FileNotFoundError(src)
    dst.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(str(src)) as source, sqlite3.connect(str(dst)) as target:
        source.backup(target)
    return dst


def database_inventory(db_path=None) -> dict:
    from database.database import init_db
    from sqlalchemy import inspect
    engine = init_db(db_path)
    names = ["classification_jobs", "classification_results", "validation_history", "classifications",
             "national_categories", "mapping_results", "isic_categories", "classification_notes",
             "correspondences", "reference_sources"]
    out = {}
    with engine.connect() as c:
        for name in names:
            if inspect(engine).has_table(name):
                out[name] = c.exec_driver_sql(f'SELECT COUNT(*) FROM "{name}"').scalar_one()
            else:
                out[name] = 0
    return out


def history_count(db_path=None) -> int:
    with session_scope(db_path) as s:
        return s.query(ValidationHistory).count()
