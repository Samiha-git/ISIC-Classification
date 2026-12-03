"""SYNTHETIC reference files in a temporary folder (invented codes/titles, NOT official ISIC)."""
import pandas as pd
import pytest
from core import version_manager as vm
from core.reference_loader import auto_load, detect
from pathlib import Path

ROWS = [("A", "Sec A"), ("01", "Div 1"), ("011", "Grp 11"), ("0111", "Class one"), ("0112", "Class two")]


def write(p: Path, rows=ROWS, sep=","):
    p.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rows, columns=["code", "title"]).to_csv(p, index=False, sep=sep)


def test_detect_names(tmp_path):
    d = lambda n: detect(tmp_path / n, tmp_path)
    assert d("ISIC_Rev5_structure.csv") == ("structure", "Rev.5")
    assert d("ISIC Rev.4 structure.csv") == ("structure", "Rev.4")
    assert d("isic5.xlsx") == ("structure", "Rev.5")
    assert d("Rev4/codes.csv") == ("structure", "Rev.4")
    assert d("ISIC_Rev5_explanatory_notes.csv") == ("notes", "Rev.5")
    assert d("ISIC4_to_ISIC5_correspondence.xlsx") == ("correspondence", "Rev.4->Rev.5")
    assert d("ISIC_Rev4_Rev5.csv") == ("correspondence", "Rev.4->Rev.5")
    assert d("whatever.csv") == ("structure", None)


def test_auto_load_end_to_end_and_idempotent(tmp_path):
    ref, db = tmp_path / "references", tmp_path / "a.db"
    write(ref / "ISIC_Rev5_structure.csv", sep=";")           # French-Excel style delimiter
    write(ref / "ISIC_Rev4_structure.csv")
    pd.DataFrame({"code": ["0111"], "includes": ["some included activity"]}).to_csv(ref / "ISIC_Rev5_notes.csv", index=False)
    pd.DataFrame({"ISIC4code": ["0111", "0112"], "ISIC5code": ["0111", "0112"]}).to_csv(ref / "ISIC_Rev4_to_Rev5_correspondence.csv", index=False)
    write(ref / "mystery.csv")
    r = auto_load(db, ref)
    st = {x["file"]: x["status"] for x in r["files"]}
    assert r["loaded"] == 4 and r["unrecognized"] == 1 and r["errors"] == 0
    assert st["mystery.csv"] == "unrecognized" and set(vm.installed_revisions(db)) == {"Rev.4", "Rev.5"}
    assert vm.notes_count("Rev.5", db) == 1 and len(vm.load_correspondence(db_path=db)) == 2
    assert not list((ref).glob("Rev*/")), "files must be read in place, not copied"
    r2 = auto_load(db, ref)
    assert r2["loaded"] == 0 and {x["status"] for x in r2["files"]} == {"already loaded", "unrecognized"}


def test_modified_structure_reloads_and_keeps_notes(tmp_path):
    ref, db = tmp_path / "references", tmp_path / "b.db"
    write(ref / "Rev5_structure.csv")
    pd.DataFrame({"code": ["0111"], "excludes": ["x y z"]}).to_csv(ref / "Rev5_notes.csv", index=False)
    auto_load(db, ref)
    write(ref / "Rev5_structure.csv", ROWS + [("0113", "Class three")])
    r = auto_load(db, ref)
    assert r["loaded"] == 2  # structure + notes forced back in (re-import wipes notes)
    assert vm.installed_revisions(db) == {"Rev.5": 6} and vm.notes_count("Rev.5", db) == 1


def test_notes_and_correspondence_wait_for_structures_and_bad_file_isolated(tmp_path):
    ref, db = tmp_path / "references", tmp_path / "c.db"
    pd.DataFrame({"code": ["0111"], "includes": ["z"]}).to_csv(ref / "Rev5_notes.csv", index=False) if ref.mkdir() is None else None
    (ref / "Rev4_structure.csv").write_text("foo;bar\n1;2\n")  # wrong columns
    r = auto_load(db, ref)
    st = {x["file"]: x for x in r["files"]}
    assert st["Rev5_notes.csv"]["status"] == "skipped" and st["Rev4_structure.csv"]["status"] == "error" and r["errors"] == 1


def test_identical_duplicate_reference_is_reported_and_loaded_once(tmp_path):
    ref, db = tmp_path / "references", tmp_path / "dup.db"
    write(ref / "ISIC_Rev5_structure.csv")
    write(ref / "archive" / "ISIC_Rev5_structure.csv")
    result = auto_load(db, ref)
    statuses = {r["file"]: r["status"] for r in result["files"]}
    assert result["loaded"] == 1
    assert "duplicate" in statuses.values()
    assert vm.installed_revisions(db)["Rev.5"] == len(ROWS)
