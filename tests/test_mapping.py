"""SYNTHETIC data only (invented titles / correspondences, NOT official)."""
import pandas as pd
import pytest
from core import mapping_engine as me
from core import version_manager as vm
from core.classification_engine import ClassificationEngine
from utils import audit_logger as audit

CATS = pd.DataFrame({
    "code": ["A", "01", "011", "0111", "0112", "0113", "0114"],
    "title": ["S", "D", "G", "Manufacture of wooden widgets", "Retail sale of garden gadgets",
              "Repair of electronic gizmos", "Repair of mechanical gizmos"],
    "level": ["section", "division", "group", "class", "class", "class", "class"],
    "parent_code": [None, "A", "01", "011", "011", "011", "011"], "section": ["A"] * 7})
TITLES = dict(zip(CATS.code, CATS.title))


@pytest.fixture
def eng():
    return ClassificationEngine(CATS, "Rev.5")


def nat(rows):
    return pd.DataFrame(rows, columns=["code", "title"])


def test_types(eng):
    n = nat([("N1", "Manufacture of wooden widgets"), ("N2", "Repair of gizmos"),
             ("N3", "zzzz qqqq"), ("N4", "Retail sale of garden gadgets"),
             ("N5", "Retail sale of garden gadgets and tools")])
    out = me.map_national(eng, n, "code", "title", TITLES, min_score=0.4)
    t = out.groupby("National_Code")["Mapping_Type"].first().to_dict()
    assert t["N1"] == me.ONE_TO_ONE
    assert t["N2"] == me.ONE_TO_MANY and len(out[out.National_Code == "N2"]) == 2
    assert t["N3"] == me.NONE_ and out[out.National_Code == "N3"].ISIC_Code.isna().all()
    assert t["N4"] == t["N5"] == me.MANY_TO_ONE
    assert list(out.columns) == me.MAP_COLUMNS


def test_official_table(eng):
    n = nat([("N1", "x"), ("N2", "y"), ("N3", "z"), ("N4", "w")])
    off = pd.DataFrame({"national_code": ["N1", "N2", "N2", "N3", "N4"],
                        "isic_code": ["0111", "0113", "0114", "0111", "9999"]})
    out = me.map_national(eng, n, "code", "title", TITLES, official=off)
    d = out.groupby("National_Code")["Mapping_Type"].first().to_dict()
    assert d["N2"] == me.ONE_TO_MANY and d["N1"] == d["N3"] == me.MANY_TO_ONE
    assert out[out.National_Code == "N4"].Validation_Status.iloc[0] == "invalid"
    assert (out[out.Validation_Status == "official"].Similarity_Score.isna()).all()


def test_persist_and_expert_decisions(eng, tmp_path):
    db = tmp_path / "m.db"
    f = tmp_path / "c.csv"
    CATS[["code", "title"]].to_csv(f, index=False)
    vm.import_structure(f, "Rev.5", db_path=db, reference_dir=tmp_path / "r")
    n = nat([("N1", "Manufacture of wooden widgets"), ("N2", "Retail sale of garden gadgets")])
    cid = me.save_national(n, "SYNTH", "1", "code", "title", db_path=db)
    with pytest.raises(ValueError):
        me.save_national(pd.concat([n, n]), "DUP", "1", "code", "title", db_path=db)
    out = me.map_national(eng, n, "code", "title", TITLES)
    saved = me.save_mappings(out, cid, "Rev.5", db)
    assert len(saved) == 2 and "Mapping_ID" in saved
    m1 = int(saved.Mapping_ID.iloc[0])
    assert audit.record_mapping_decision(m1, "accept", expert="e", db_path=db) == "validated"
    with pytest.raises(ValueError):
        audit.record_mapping_decision(m1, "modify", "9999", db_path=db)
    with pytest.raises(ValueError, match="valid ISIC.*class"):
        audit.record_mapping_decision(m1, "modify", "01", db_path=db)
    assert audit.record_mapping_decision(m1, "modify", "0113", me.CLOSE, db_path=db) == "modified"
    again = me.save_mappings(out, cid, "Rev.5", db)  # rerun keeps expert decision, no duplicate
    assert len(again) == 2 and again.iloc[0].ISIC_Code == "0113"
    st = me.mapping_stats(db)
    assert st["national_codes"] == 2 and st["mapped"] == 2 and st["validated"] == 1


def _install(tmp_path, db):
    for rev, rows in {"Rev.4": [("0111", "Alpha"), ("0112", "Beta"), ("0113", "Gamma"), ("0114", "Old")],
                      "Rev.5": [("0111", "Alpha"), ("0112", "Beta changed"), ("0120", "Gamma x"),
                                ("0121", "Split a"), ("0122", "Split b"), ("0199", "Brand new")]}.items():
        f = tmp_path / f"{rev}.csv"
        pd.DataFrame(rows, columns=["code", "title"]).to_csv(f, index=False)
        vm.import_structure(f, rev, db_path=db, reference_dir=tmp_path / "r")


def test_compare_code_based_and_official(tmp_path):
    db = tmp_path / "v.db"
    _install(tmp_path, db)
    c = vm.compare_revisions(db).set_index(["Rev4_Code", "Rev5_Code"])["Change_Type"]
    assert c[("0111", "0111")] == "Unchanged" and c[("0112", "0112")] == "Title changed"
    corr = tmp_path / "corr.csv"
    pd.DataFrame({"ISIC4code": ["0111", "0112", "0113", "0113", "0114", "0111"],
                  "ISIC5code": ["0111", "0112", "0121", "0122", "0112", "0120"]}).to_csv(corr, index=False)
    assert vm.import_correspondence(corr, "Rev.4", "Rev.5", db_path=db) == 6
    d = vm.compare_revisions(db)
    types = d.groupby("Rev4_Code")["Change_Type"].agg(set).to_dict()
    assert types["0113"] == {"Split"} and types["0114"] == {"Merged"}
    assert types["0111"] == {"Split"}  # 0111 -> 0111 and 0120
    assert "New" in set(d.Change_Type) and set(d.Basis) == {"Official correspondence"}


def test_compare_all_levels(tmp_path):
    db = tmp_path / "lv.db"
    r4 = [("A", "Sec A"), ("01", "Div 1"), ("011", "Grp 11"), ("0111", "C1"), ("0112", "C2"),
          ("B", "Sec B"), ("02", "Div 2"), ("021", "Grp 21"), ("0211", "C3")]
    r5 = [("A", "Sec A"), ("01", "Div 1"), ("011", "Grp 11"), ("0111", "C1"),
          ("B", "Sec B"), ("02", "Div 2"), ("021", "Grp 21"), ("0211", "C3")]
    for rev, rows in (("Rev.4", r4), ("Rev.5", r5)):
        f = tmp_path / f"{rev}.csv"
        pd.DataFrame(rows, columns=["code", "title"]).to_csv(f, index=False)
        vm.import_structure(f, rev, db_path=db, reference_dir=tmp_path / "r")
    # code-based fallback works at every level
    assert vm.compare_revisions(db, level="division").set_index("Rev4_Code").Change_Type["01"] == "Unchanged"
    assert (vm.compare_revisions(db, level="section").Level == "section").all()
    corr = tmp_path / "c.csv"
    pd.DataFrame({"from_code": ["0111", "0112", "0211"], "to_code": ["0111", "0211", "0211"]}).to_csv(corr, index=False)
    vm.import_correspondence(corr, "Rev.4", "Rev.5", db_path=db)
    div = vm.compare_revisions(db, level="division").groupby("Rev4_Code").Change_Type.agg(set).to_dict()
    assert div["01"] == {"Many-to-many"} and div["02"] == {"Merged"}  # 01 -> {01, 02}; 02 receives from 01 and 02
    sec = vm.compare_revisions(db, level="section").groupby("Rev4_Code").Change_Type.agg(set).to_dict()
    assert sec["A"] == {"Many-to-many"} and sec["B"] == {"Merged"}
    grp = vm.compare_revisions(db, level="group")
    assert grp.Basis.iloc[0].endswith("(derived from class-level pairs)")
    with pytest.raises(ValueError):
        vm.compare_revisions(db, level="bogus")
