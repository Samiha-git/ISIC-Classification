import sqlite3
import pandas as pd
from database.database import init_db, session_scope
from database.models import ClassificationJob, ClassificationResult, ValidationHistory, Classification, MappingResult
from core import data_management as dm


def test_delete_job_removes_results_but_keeps_audit(tmp_path):
    db = tmp_path / 'test.db'
    init_db(db)
    with session_scope(db) as s:
        j = ClassificationJob(job_type='bulk', n_records=1)
        s.add(j); s.flush(); jid = j.id
        s.add(ClassificationResult(job_id=jid, original_description='x'))
        s.add(ValidationHistory(object_type='classification', object_id=1, action='accept'))
    assert dm.delete_job(jid, db) == 1
    assert dm.jobs_frame(db).empty
    assert dm.history_count(db) == 1


def test_delete_undecided_mappings_preserves_expert_decisions(tmp_path):
    db = tmp_path / 'map.db'
    init_db(db)
    with session_scope(db) as s:
        c = Classification(name='Test', version='1', kind='national')
        s.add(c); s.flush(); cid = c.id
        s.add_all([
            MappingResult(classification_id=cid, national_code='1', isic_revision='Rev.5', validation_status='suggested'),
            MappingResult(classification_id=cid, national_code='2', isic_revision='Rev.5', validation_status='validated'),
            MappingResult(classification_id=cid, national_code='3', isic_revision='Rev.5', validation_status='rejected'),
        ])
    assert dm.delete_undecided_mappings(cid, 'Rev.5', db) == 1
    inv = dm.mapping_inventory(db)
    assert int(inv.iloc[0]['rows']) == 2


def test_backup_is_consistent_sqlite_copy(tmp_path):
    db = tmp_path / 'source.db'; init_db(db)
    target = dm.backup_database(db, tmp_path / 'backup.db')
    with sqlite3.connect(target) as c:
        assert c.execute('PRAGMA integrity_check').fetchone()[0] == 'ok'
