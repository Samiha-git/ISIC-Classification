"""SYNTHETIC data only (invented codes/titles, NOT official ISIC)."""
import pandas as pd
import pytest
from core import quality, version_manager as vm
from core.classification_engine import ClassificationEngine, classify_dataframe
from core.validation_engine import CodeValidator, description_flags, validate_dataset
from utils import audit_logger as audit

R5 = pd.DataFrame({
    "code": ["A", "01", "011", "0111", "0112", "B", "02", "0200", "0299"],
    "title": ["S", "D", "G", "Manufacture of wooden widgets", "Repair of electronic gizmos", "S2", "D2", "Orphan class", "Skip"],
    "level": ["section", "division", "group", "class", "class", "section", "division", "class", "class"],
    "parent_code": [None, "A", "01", "011", "011", None, "B", "ZZZ", "01"],
    "section": ["A"] * 5 + ["B"] * 4})
R4 = pd.DataFrame({"code": ["A", "01", "011", "0113"], "title": ["S", "D", "G", "Old gizmos"],
                   "level": ["section", "division", "group", "class"], "parent_code": [None, "A", "01", "011"],
                   "section": ["A"] * 4})


@pytest.fixture
def val():
    return CodeValidator({"Rev.5": R5, "Rev.4": R4})


def test_code_checks(val):
    assert val.check("0111", "Rev.5") == []
    assert val.check("01.11", "Rev.5") == []
    assert val.check("0113", "Rev.5") == ["code_not_in_Rev.5", "exists_in:Rev.4"]
    assert val.check("011", "Rev.5")[0].startswith("wrong_level:group")
    assert val.check("0200", "Rev.5") == ["hierarchy_broken:parent_ZZZ_missing"]
    assert val.check("0299", "Rev.5")[0].startswith("parent_prefix_mismatch")
    assert val.check("", "Rev.5") == ["empty_code"]
    assert val.check("0111", "Rev.9") == ["revision_not_installed:Rev.9"]


def test_description_flags():
    f = description_flags(["", "services", "x", "farming, fishing and trading", "wooden widgets", "Wooden  widgets!"])
    assert list(f.Empty) == [True, False, False, False, False, False]
    assert f.Generic[1] and f.TooShort[2] and f.MultipleActivities[3] and f.Ambiguous[3]
    assert f.Duplicate[4] and f.Duplicate[5] and not f.Duplicate[0]


def test_validate_dataset(val):
    df = pd.DataFrame({"id": [1, 2, 3, 4, 5], "d": ["manufacture of wooden widgets", "manufacture of wooden widgets",
                                                  "repair of electronic gizmos", "zz", "something else here"],
                       "c": ["0111", "0112", "0113", "0111", ""]})
    eng = ClassificationEngine(R5, "Rev.5")
    res, s = validate_dataset(df, "id", "d", "c", "Rev.5", val, engine=eng)
    assert s["Invalid codes"] == 1 and s["Missing codes"] == 1 and s["Valid codes"] == 3
    assert s["Inconsistent descriptions (records)"] == 2  # same text, two codes
    assert "code_not_among_top_candidates" in res.Description_Flags[1]
    assert bool(res.Needs_Expert_Review[2]) and not bool(res.Needs_Expert_Review[4])


def test_quality_from_stored_results_and_bulk(tmp_path):
    db = tmp_path / "q.db"
    f = tmp_path / "c.csv"
    R5[["code", "title"]].to_csv(f, index=False)
    vm.import_structure(f, "Rev.5", db_path=db, reference_dir=tmp_path / "r")
    eng = ClassificationEngine(R5, "Rev.5")
    df = pd.DataFrame({"id": ["a", "b", "c", "d"], "d": ["manufacture of wooden widgets", "repair of electronic gizmos",
                                                       "repair of electronic gizmos", "zzzz"]})
    out = classify_dataframe(eng, df, "id", "d", top_k=2)
    _, ids = audit.record_job(out, "bulk", "Rev.5", "en", {}, 4, db_path=db)
    rec = quality.records(quality.results_frame(db))
    assert len(rec) == 4 and set(rec.status) == {"pending", "unclassified"}
    first = [int(x) for x in rec[rec.machine_code.notna()].result_id][:2]
    assert audit.record_bulk_decision(first, "accept", "e", db_path=db) == 2
    rec = quality.records(quality.results_frame(db))
    assert (rec.status == "validated").sum() == 2
    k = quality.kpis(rec, CodeValidator.from_db(db))
    assert k["Total records processed"] == 4 and k["Expert-validated"] == 2 and k["Unclassified"] == 1
    assert k["Invalid codes"] == 0 and k["Classification coverage"] == "75.0%"
    d = quality.distribution(rec, quality.lookup(db), "section")
    assert set(d.Basis) == {"Machine proposal", "Expert-validated"}
    assert audit.dashboard_stats(db)["validated"] == 2
    assert len(quality.load_history(db)) == 2


def test_paginate_records_over_7000_rows():
    df = pd.DataFrame({"record": range(7005)})
    first, m1 = quality.paginate_records(df, 1, 1000)
    second, m2 = quality.paginate_records(df, 2, 1000)
    last, ml = quality.paginate_records(df, 99, 1000)
    assert len(first) == 1000 and first.record.iloc[0] == 0 and first.record.iloc[-1] == 999
    assert len(second) == 1000 and second.record.iloc[0] == 1000
    assert len(last) == 5 and last.record.iloc[0] == 7000 and last.record.iloc[-1] == 7004
    assert m1["total_pages"] == 8 and m2["page"] == 2 and ml["page"] == 8


def test_bulk_reject_rejects_all_candidate_alternatives(tmp_path):
    db = tmp_path / "bulk_reject.db"
    f = tmp_path / "ref.csv"
    R5[["code", "title"]].to_csv(f, index=False)
    vm.import_structure(f, "Rev.5", db_path=db, reference_dir=tmp_path / "r")
    eng = ClassificationEngine(R5, "Rev.5")
    df = pd.DataFrame({"id": ["a", "b"], "d": [
        "manufacture of wooden widgets", "repair of electronic gizmos"]})
    out = classify_dataframe(eng, df, "id", "d", top_k=2)
    # Add a second ranked candidate for the first source record to exercise alternatives.
    alternative = out.iloc[[0]].copy()
    alternative["Proposed_ISIC_Code"] = "0112"
    alternative["Candidate_Rank"] = 2
    out = pd.concat([out.iloc[[0]], alternative, out.iloc[[1]]], ignore_index=True)
    _, ids = audit.record_job(out, "bulk", "Rev.5", "en", {}, 2, db_path=db)
    records = quality.records(quality.results_frame(db))
    target = int(records.iloc[0].result_id)
    assert audit.record_bulk_decision([target], "reject", "expert", db_path=db) == 1
    raw = quality.results_frame(db)
    rejected = raw[raw.job_id == raw.loc[raw.id.eq(target), "job_id"].iloc[0]]
    # The selected source record is the first group in this job; all its alternatives are rejected.
    assert rejected[rejected.id.isin([target, target + 1])].validation_status.eq("rejected").all()
    after = quality.records(raw)
    assert after.iloc[0].status == "rejected"


def test_bulk_job_can_be_restored_after_navigation_and_reflect_decisions(tmp_path):
    db = tmp_path / "restore_bulk.db"
    ref = tmp_path / "restore_ref.csv"
    R5[["code", "title"]].to_csv(ref, index=False)
    vm.import_structure(ref, "Rev.5", db_path=db, reference_dir=tmp_path / "references")

    eng = ClassificationEngine(R5, "Rev.5")
    source = pd.DataFrame({"id": ["business-1"], "d": ["manufacture of wooden widgets"]})
    out = classify_dataframe(eng, source, "id", "d", top_k=2)
    first = out.iloc[[0]].copy()
    alternative = first.copy()
    alternative["Proposed_ISIC_Code"] = "0112"
    alternative["ISIC_Class_Title"] = "Repair of electronic gizmos"
    alternative["Candidate_Rank"] = 2
    out = pd.concat([first, alternative], ignore_index=True)

    job_id, result_ids = audit.record_job(out, "bulk", "Rev.5", "en", {"file": "sample.csv"}, 1,
                                          db_path=db)
    jobs = audit.list_bulk_jobs(db_path=db)
    assert jobs[0]["id"] == job_id
    assert jobs[0]["n_records"] == 1

    restored = audit.bulk_job_results(job_id, db_path=db)
    assert len(restored) == 2
    assert restored.iloc[0]["ISIC_Class_Title"] == "Manufacture of wooden widgets"
    assert restored["Validation_Status"].eq("suggested").all()

    # Accepting candidate 2 should be visible in the restored output immediately;
    # candidate 1 becomes not_selected, not lost.
    audit.record_candidate_decision(result_ids[1], "accept", db_path=db)
    refreshed = audit.bulk_job_results(job_id, db_path=db)
    assert refreshed.iloc[0]["Validation_Status"] == "not_selected"
    assert refreshed.iloc[1]["Validation_Status"] == "validated"
    assert refreshed.iloc[1]["Validated_ISIC_Code"] == "0112"

    candidates = quality.candidates_for_record(result_ids[0], db_path=db)
    assert "isic_revision" in candidates.columns
    assert len(candidates) == 2


def test_validation_jobs_are_separated_by_bulk_job_id(tmp_path):
    db = tmp_path / "multiple_validation_jobs.db"
    ref = tmp_path / "multi_ref.csv"
    R5[["code", "title"]].to_csv(ref, index=False)
    vm.import_structure(ref, "Rev.5", db_path=db, reference_dir=tmp_path / "references")

    eng = ClassificationEngine(R5, "Rev.5")
    source_a = pd.DataFrame({"id": ["A-1"], "d": ["manufacture of wooden widgets"]})
    source_b = pd.DataFrame({"id": ["B-1"], "d": ["repair of electronic gizmos"]})
    out_a = classify_dataframe(eng, source_a, "id", "d", top_k=2)
    out_b = classify_dataframe(eng, source_b, "id", "d", top_k=2)

    job_a, _ = audit.record_job(out_a, "bulk", "Rev.5", "en", {"file": "file_A.csv"}, 1,
                                db_path=db)
    job_b, _ = audit.record_job(out_b, "bulk", "Rev.5", "en", {"file": "file_B.csv"}, 1,
                                db_path=db)

    jobs = audit.list_bulk_jobs(db_path=db)
    assert {job["id"] for job in jobs} == {job_a, job_b}
    all_records = quality.records(quality.results_frame(db))
    selected_a = all_records[all_records.job_id.eq(job_a)]
    selected_b = all_records[all_records.job_id.eq(job_b)]
    assert len(selected_a) == len(selected_b) == 1
    assert selected_a.iloc[0].business_id == "A-1"
    assert selected_b.iloc[0].business_id == "B-1"
