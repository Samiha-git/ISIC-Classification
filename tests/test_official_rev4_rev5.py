"""Integration checks against the supplied UNSD ISIC Rev.4/Rev.5 source files."""
from pathlib import Path
import shutil

from core import version_manager as vm


def test_official_rev4_rev5_and_correspondence(tmp_path):
    root = Path(__file__).resolve().parents[1]
    official = root / "data" / "official_sources"
    db = tmp_path / "official.db"
    refs = tmp_path / "refs"

    rev4 = official / "ISIC_Rev4_structure.txt"
    rev5 = official / "ISIC_Rev5_structure.csv"
    corr = official / "ISIC_Rev4_to_Rev5_correspondence.xlsx"
    assert all(p.exists() for p in (rev4, rev5, corr))

    assert vm.import_structure(rev4, "Rev.4", db_path=db, reference_dir=refs) == 766
    assert vm.import_structure(rev5, "Rev.5", db_path=db, reference_dir=refs) == 830
    assert vm.import_correspondence(corr, "Rev.4", "Rev.5", db_path=db) == 605

    r4 = vm.get_categories("Rev.4", db_path=db)
    r5 = vm.get_categories("Rev.5", db_path=db)
    assert r4["level"].value_counts().to_dict() == {
        "class": 419, "group": 238, "division": 88, "section": 21
    }
    assert r5["level"].value_counts().to_dict() == {
        "class": 463, "group": 258, "division": 87, "section": 22
    }

    links = vm.load_correspondence(db_path=db)
    assert len(links) == 605
    assert links["from_code"].nunique() == 419
    assert links["to_code"].nunique() == 463
    assert links["change_type"].notna().sum() == 357
    assert links["from_code_with_section"].notna().all()
    assert links["to_code_with_section"].notna().all()
    assert links["from_code"].str.fullmatch(r"\d{4}").all()
    assert links["to_code"].str.fullmatch(r"\d{4}").all()

    compared = vm.compare_revisions(db_path=db, level="class")
    assert len(compared) == 605
    assert compared["Basis"].eq("Official correspondence").all()
    assert compared["GSIM_Change_Type"].notna().any()
    assert compared["Official_Change_Description"].notna().any()
    assert {"Split", "Merged", "Many-to-many"}.intersection(set(compared["Change_Type"]))


def test_official_reference_files_auto_load_including_txt(tmp_path):
    from core.reference_loader import auto_load

    root = Path(__file__).resolve().parents[1]
    refs = tmp_path / "references"
    refs.mkdir()
    official = root / "data" / "official_sources"
    shutil.copy2(official / "ISIC_Rev4_structure.txt", refs / "ISIC_Rev4_structure.txt")
    shutil.copy2(official / "ISIC_Rev5_structure.csv", refs / "ISIC_Rev5_structure.csv")
    shutil.copy2(official / "ISIC_Rev4_to_Rev5_correspondence.xlsx",
                 refs / "ISIC_Rev4_to_Rev5_correspondence.xlsx")

    result = auto_load(db_path=tmp_path / "auto.db", reference_dir=refs)
    assert result["loaded"] == 3
    assert result["errors"] == 0
    assert {row["status"] for row in result["files"]} == {"loaded"}


def test_failed_correspondence_import_does_not_replace_official_table(tmp_path):
    import pandas as pd
    import pytest

    root = Path(__file__).resolve().parents[1]
    official = root / "data" / "official_sources"
    db = tmp_path / "safe.db"
    vm.import_structure(official / "ISIC_Rev4_structure.txt", "Rev.4", db_path=db,
                        reference_dir=tmp_path / "refs")
    vm.import_structure(official / "ISIC_Rev5_structure.csv", "Rev.5", db_path=db,
                        reference_dir=tmp_path / "refs")
    vm.import_correspondence(official / "ISIC_Rev4_to_Rev5_correspondence.xlsx",
                             "Rev.4", "Rev.5", db_path=db)
    bad = tmp_path / "bad.csv"
    pd.DataFrame({"from_code": ["9999"], "to_code": ["8888"]}).to_csv(bad, index=False)
    with pytest.raises(ValueError, match="absent from the installed structures"):
        vm.import_correspondence(bad, "Rev.4", "Rev.5", db_path=db)
    assert len(vm.load_correspondence(db_path=db)) == 605


def test_code_explorer_expands_hierarchy_and_preserves_official_metadata(tmp_path):
    root = Path(__file__).resolve().parents[1]
    official = root / "data" / "official_sources"
    db = tmp_path / "explorer.db"
    refs = tmp_path / "refs"
    vm.import_structure(official / "ISIC_Rev4_structure.txt", "Rev.4", db_path=db, reference_dir=refs)
    vm.import_structure(official / "ISIC_Rev5_structure.csv", "Rev.5", db_path=db, reference_dir=refs)
    vm.import_correspondence(official / "ISIC_Rev4_to_Rev5_correspondence.xlsx", "Rev.4", "Rev.5", db_path=db)

    # A class query returns its own official correspondence row(s).
    class_result = vm.explore_code_correspondence("Rev.4", "6201", db_path=db)
    assert not class_result.empty
    assert class_result["Source_Code"].eq("6201").all()
    assert {"GSIM_Change_Type", "Official_Change_Description", "Relationship"} <= set(class_result)

    # A division query expands to all descendant classes, not just a code-prefix guess.
    division = vm.explore_code_correspondence("Rev.4", "62", db_path=db)
    assert not division.empty
    assert division["Source_Code"].str.startswith("62").all()
    assert division["Source_Code"].nunique() > 1

    # Reverse exploration starts from Rev.5 and returns Rev.4 as its target.
    rev5_code = class_result.iloc[0]["Target_Code"]
    reverse = vm.explore_code_correspondence("Rev.5", rev5_code, db_path=db)
    assert not reverse.empty
    assert reverse["Source_Code"].eq(rev5_code).all()
    assert reverse["Target_Code"].str.fullmatch(r"\d{4}").all()

    hierarchy = vm.get_hierarchy_path("Rev.4", "6201", db_path=db)
    assert [row["level"] for row in hierarchy] == ["section", "division", "group", "class"]
    assert vm.explore_code_correspondence("Rev.4", "NOT_A_CODE", db_path=db).empty
