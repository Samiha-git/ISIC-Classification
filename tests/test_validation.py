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


def test_candidate_reject_is_individual_and_accept_marks_siblings_not_selected(tmp_path):
    db = tmp_path / "candidate_decisions.db"
    f = tmp_path / "ref.csv"
    R5[["code", "title"]].to_csv(f, index=False)
    vm.import_structure(f, "Rev.5", db_path=db, reference_dir=tmp_path / "r")
    eng = ClassificationEngine(R5, "Rev.5")
    df = pd.DataFrame({"id": ["a"], "d": ["manufacture of wooden widgets"]})
    out = classify_dataframe(eng, df, "id", "d", top_k=2)
    alternative = out.iloc[[0]].copy()
    alternative["Proposed_ISIC_Code"] = "0112"
    alternative["Candidate_Rank"] = 2
    out = pd.concat([out.iloc[[0]], alternative], ignore_index=True)
    _, ids = audit.record_job(out, "bulk", "Rev.5", "en", {}, 1, db_path=db)

    # Reject only the first candidate: its sibling remains pending/suggested.
    audit.record_candidate_decision(ids[0], "reject", "expert", db_path=db)
    raw = quality.results_frame(db)
    assert raw.loc[raw.id.eq(ids[0]), "validation_status"].iloc[0] == "rejected"
    assert raw.loc[raw.id.eq(ids[1]), "validation_status"].iloc[0] == "suggested"

    # Accept the second candidate: it is validated and every sibling becomes not_selected.
    audit.record_candidate_decision(ids[1], "accept", "expert", db_path=db)
    raw = quality.results_frame(db)
    assert raw.loc[raw.id.eq(ids[1]), "validation_status"].iloc[0] == "validated"
    assert raw.loc[raw.id.eq(ids[0]), "validation_status"].iloc[0] == "not_selected"
    history = quality.load_history(db)
    assert "not_selected" in set(history.Action)
    assert quality.records(raw).iloc[0].status == "validated"


def test_bulk_accept_marks_alternative_candidates_not_selected(tmp_path):
    db = tmp_path / "bulk_accept_candidates.db"
    f = tmp_path / "ref.csv"
    R5[["code", "title"]].to_csv(f, index=False)
    vm.import_structure(f, "Rev.5", db_path=db, reference_dir=tmp_path / "r")
    eng = ClassificationEngine(R5, "Rev.5")
    df = pd.DataFrame({"id": ["a"], "d": ["manufacture of wooden widgets"]})
    out = classify_dataframe(eng, df, "id", "d", top_k=2)
    alternative = out.iloc[[0]].copy()
    alternative["Proposed_ISIC_Code"] = "0112"
    alternative["Candidate_Rank"] = 2
    out = pd.concat([out.iloc[[0]], alternative], ignore_index=True)
    _, ids = audit.record_job(out, "bulk", "Rev.5", "en", {}, 1, db_path=db)
    assert audit.record_bulk_decision([ids[0]], "accept", "expert", db_path=db) == 1
    raw = quality.results_frame(db)
    assert raw.loc[raw.id.eq(ids[0]), "validation_status"].iloc[0] == "validated"
    assert raw.loc[raw.id.eq(ids[1]), "validation_status"].iloc[0] == "not_selected"
