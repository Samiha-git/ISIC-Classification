"""SYNTHETIC data only. The semantic tests use a tiny concept-dictionary encoder as a TEST DOUBLE:
they verify the integration logic, NOT the quality of any real multilingual model."""
import numpy as np
import pandas as pd
import pytest
from core import version_manager as vm
from core.classification_engine import ClassificationEngine, _confidence
from core.semantic_engine import SemanticEngine, semantic_status
from utils.text_cleaner import normalize_text

CATS = pd.DataFrame({
    "code": ["A", "01", "011", "0111", "0112", "0113", "0114"],
    "title": ["S", "D", "G", "Manufacture of wooden widgets", "Repair of electronic gizmos",
              "Retail sale of garden gadgets", "Manufacture of plastic widgets"],
    "level": ["section", "division", "group", "class", "class", "class", "class"],
    "parent_code": [None, "A", "01", "011", "011", "011", "011"], "section": ["A"] * 7})
NOTES = {"0112": {"includes": ["fixing of doohickeys"]},
         "0111": {"excludes": ["manufacture of plastic widgets (see 0114)"]}}
CONCEPTS = {"fabrication": "make", "manufacture": "make", "bois": "wood", "wooden": "wood",
            "objets": "widget", "widgets": "widget", "repair": "repair", "gizmos": "gizmo",
            "reparation": "repair", "electronic": "electronic", "electroniques": "electronic"}


class FakeEncoder:
    calls = 0

    def encode(self, texts, **kw):
        FakeEncoder.calls += 1
        names = sorted(set(CONCEPTS.values()))
        out = np.zeros((len(texts), len(names)), dtype=np.float32)
        for i, t in enumerate(texts):
            for w in normalize_text(t).split():
                if w in CONCEPTS:
                    out[i, names.index(CONCEPTS[w])] += 1
        n = np.linalg.norm(out, axis=1, keepdims=True)
        return out / np.where(n == 0, 1, n)


@pytest.fixture
def store(tmp_path):
    db = tmp_path / "n.db"
    f = tmp_path / "c.csv"
    CATS[["code", "title"]].to_csv(f, index=False)
    vm.import_structure(f, "Rev.5", db_path=db, reference_dir=tmp_path / "r")
    return db, tmp_path


def test_import_notes_wide_long_and_errors(store):
    db, tmp = store
    wide = tmp / "w.csv"
    pd.DataFrame({"Code": ["0111", "0112", "9999"], "Includes": ["- wooden toys\nwooden boxes", "fixing of doohickeys", "x"],
                  "Excludes": ["plastic widgets (see 0114)", None, None]}).to_csv(wide, index=False)
    r = vm.import_notes(wide, "Rev.5", db_path=db, reference_dir=tmp / "r")
    assert r["notes_imported"] == 4 and r["unknown_codes"] == ["9999"] and vm.notes_count("Rev.5", db) == 4
    long = tmp / "l.csv"
    pd.DataFrame({"code": ["0113"], "note_type": ["Explanatory note"], "text": ["Sale of gardening goods"]}).to_csv(long, index=False)
    vm.import_notes(long, "Rev.5", db_path=db, reference_dir=tmp / "r")
    assert vm.notes_count("Rev.5", db) == 1  # replaced, not appended
    with pytest.raises(ValueError):
        vm.import_notes(long, "Rev.4", db_path=db, reference_dir=tmp / "r")
    bad = tmp / "b.csv"
    pd.DataFrame({"code": ["0111"], "foo": ["x"]}).to_csv(bad, index=False)
    with pytest.raises(ValueError):
        vm.import_notes(bad, "Rev.5", db_path=db, reference_dir=tmp / "r")


def test_inclusion_notes_feed_tfidf_and_engine_from_db(store):
    db, tmp = store
    wide = tmp / "w.csv"
    pd.DataFrame({"code": ["0112"], "includes": ["fixing of doohickeys"]}).to_csv(wide, index=False)
    vm.import_notes(wide, "Rev.5", db_path=db, reference_dir=tmp / "r")
    plain = ClassificationEngine(CATS, "Rev.5")
    assert plain.classify("fixing of doohickeys").status == "inconclusive"
    eng = ClassificationEngine.from_db("Rev.5", db_path=db)
    o = eng.classify("fixing of doohickeys")
    assert o.candidates[0].code == "0112" and o.candidates[0].inclusion_hits


def test_exclusion_rule_flags_and_downgrades():
    eng = ClassificationEngine(CATS, "Rev.5", notes=NOTES)
    o = eng.classify("manufacture of plastic widgets", top_k=3)
    wood = next(c for c in o.candidates if c.code == "0111")
    assert wood.exclusion_hits and "0114" in wood.exclusion_hits[0][1] and "EXCLUSION" in wood.rationale
    assert _confidence(0.9, 0.5, False, 1, True, True) == "Medium"
    assert _confidence(0.9, 0.5, False, 1, True, False) == "High"
    assert _confidence(0.9, 0.5, False, 1, False, False) == "Medium"  # semantic-only cannot be High


def test_semantic_cross_language_and_cap():
    q = "fabrication d'objets en bois"
    assert ClassificationEngine(CATS, "Rev.5").classify(q, "fr").status == "inconclusive"
    eng = ClassificationEngine(CATS, "Rev.5", semantic_encoder=FakeEncoder())
    assert eng.semantic_enabled
    o = eng.classify(q, "fr")
    top = o.candidates[0]
    assert top.code == "0111" and top.semantic and top.semantic > 0.35 and top.confidence != "High"
    assert "Semantic similarity only" in top.rationale
    assert eng.classify("xyzzy qwerty", "fr").status == "inconclusive"


def test_embedding_cache_and_status(tmp_path):
    FakeEncoder.calls = 0
    SemanticEngine(FakeEncoder(), list(CATS.title), tmp_path, "m")
    first = FakeEncoder.calls
    SemanticEngine(FakeEncoder(), list(CATS.title), tmp_path, "m")
    assert FakeEncoder.calls == first  # loaded from disk
    ok, msg = semantic_status(tmp_path / "missing")
    assert ok is False and msg
