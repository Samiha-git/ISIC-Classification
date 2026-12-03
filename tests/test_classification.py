"""SYNTHETIC reference (invented titles, NOT official ISIC) used to test the engine."""
import pandas as pd
import pytest
from core.classification_engine import ClassificationEngine, classify_dataframe, evaluate, OUTPUT_COLUMNS
from utils.text_cleaner import normalize_text
from utils import audit_logger as audit
from core import version_manager as vm

CATS = pd.DataFrame({
    "code": ["A", "01", "011", "0111", "0112", "0113", "02", "021", "0211"],
    "title": ["SYNTH s", "SYNTH d", "SYNTH g", "Manufacture of wooden widgets",
              "Retail sale of garden gadgets", "Repair of electronic gizmos", "d2", "g2",
              "Wholesale of paper products"],
    "level": ["section", "division", "group", "class", "class", "class", "division", "group", "class"],
    "parent_code": [None, "A", "01", "011", "011", "011", "A", "02", "021"],
    "section": ["A"] * 9,
})


@pytest.fixture
def eng():
    return ClassificationEngine(CATS, "Rev.5")


def test_normalize_multilingual():
    assert normalize_text("  Fabrication d'Éléments, en BOIS! ") == "fabrication d elements en bois"
    assert normalize_text("تَصْنِيع الأثاث") == normalize_text("تصنيع الاثاث")
    assert normalize_text(None) == ""


def test_exact_is_high(eng):
    o = eng.classify("Manufacture of wooden widgets")
    assert o.candidates[0].code == "0111" and o.candidates[0].exact and o.candidates[0].confidence == "High"


def test_fuzzy_typo_and_multiple_candidates(eng):
    o = eng.classify("retail sale of gardn gadgets and repair", top_k=3)
    assert o.candidates[0].code == "0112" and len(o.candidates) >= 2
    assert all(c.confidence != "High" or c.rank == 1 for c in o.candidates)


def test_inconclusive_and_empty(eng):
    assert eng.classify("xyzzy qwerty").status == "inconclusive"
    assert eng.classify("").status == "empty"


def test_bulk_schema_and_dedup(eng):
    df = pd.DataFrame({"id": [1, 2, 3], "d": ["repair of electronic gizmos"] * 2 + ["zzzz"]})
    out = classify_dataframe(eng, df, "id", "d", top_k=2)
    assert list(out.columns) == OUTPUT_COLUMNS
    assert out[out.Business_ID == 3].Validation_Status.iloc[0] == "unclassified"
    assert (out[out.Candidate_Rank == 1].Proposed_ISIC_Code.iloc[:2] == "0113").all()


def test_evaluate(eng):
    t = pd.DataFrame({"d": ["wholesale of paper products", "zzzz"], "c": ["0211", "0111"]})
    m = evaluate(eng, t, "d", "c")
    assert m["top1"] == 0.5 and m["inconclusive_rate"] == 0.5


def test_decisions_recorded(eng, tmp_path):
    db = tmp_path / "d.db"
    cats = tmp_path / "c.csv"
    CATS[["code", "title"]].to_csv(cats, index=False)
    vm.import_structure(cats, "Rev.5", db_path=db, reference_dir=tmp_path / "r")
    df = classify_dataframe(eng, pd.DataFrame({"id": ["x"], "d": ["repair of electronic gizmos"]}), "id", "d")
    _, ids = audit.record_job(df, "individual", "Rev.5", "en", {}, 1, db_path=db)
    assert audit.record_decision(ids[0], "accept", expert="e", db_path=db) == "validated"
    with pytest.raises(ValueError):
        audit.record_decision(ids[0], "modify", "9999", db_path=db)
    # Existing division code must not be accepted as a final class-level decision.
    with pytest.raises(ValueError, match="valid ISIC.*class"):
        audit.record_decision(ids[0], "modify", "01", db_path=db)
    assert audit.record_decision(ids[0], "modify", "0111", db_path=db) == "modified"
    assert audit.dashboard_stats(db)["validated"] == 1


def test_confidence_margin_uses_hidden_second_candidate(eng):
    import numpy as np

    # A restrictive display threshold and top_k=1 must not hide a close runner-up.
    row = np.array([0.80, 0.70, 0.10], dtype=np.float32)
    lexical = np.array([0.80, 0.70, 0.10], dtype=np.float32)
    zeros = np.zeros(3, dtype=np.float32)
    candidates = eng._candidates("wooden widgets", row, lexical, zeros, zeros,
                                 None, set(), top_k=1, min_score=0.75)
    assert len(candidates) == 1
    assert candidates[0].score == pytest.approx(0.80)
    assert candidates[0].confidence == "Medium"
    assert "Close alternatives exist" in candidates[0].rationale


def test_classify_many_rejects_invalid_controls(eng):
    with pytest.raises(ValueError, match="top_k"):
        eng.classify_many(["wooden widgets"], top_k=0)
    with pytest.raises(ValueError, match="chunk"):
        eng.classify_many(["wooden widgets"], chunk=0)
    with pytest.raises(ValueError, match="min_score"):
        eng.classify_many(["wooden widgets"], min_score=1.1)
