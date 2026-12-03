"""Uses a SYNTHETIC mini-structure (fake codes/titles, NOT official ISIC data)."""
import pandas as pd
from pathlib import Path
import pytest
from core import version_manager as vm

SYNTHETIC = pd.DataFrame({
    "code": ["A", "01", "011", "0111", "0112"],
    "title": ["SYNTH section", "SYNTH division", "SYNTH group", "SYNTH class 1", "SYNTH class 2"],
    "parent_code": ["", "A", "01", "011", "011"],
})


@pytest.fixture
def env(tmp_path):
    f = tmp_path / "synthetic.csv"
    SYNTHETIC.to_csv(f, index=False)
    return f, tmp_path / "t.db", tmp_path / "refs"


def test_import_and_hierarchy(env):
    f, db, refs = env
    n = vm.import_structure(f, "Rev.5", db_path=db, reference_dir=refs)
    assert n == 5
    df = vm.get_categories("Rev.5", db_path=db)
    assert set(df["level"]) == {"section", "division", "group", "class"}
    assert (df["section"] == "A").all()
    assert vm.installed_revisions(db) == {"Rev.5": 5}


def test_version_specific_validation(env):
    f, db, refs = env
    vm.import_structure(f, "Rev.5", db_path=db, reference_dir=refs)
    assert vm.code_exists("Rev.5", "0111", db_path=db)
    assert not vm.code_exists("Rev.4", "0111", db_path=db)


def test_rejects_bad_columns_and_extension(env, tmp_path):
    bad = tmp_path / "bad.csv"
    pd.DataFrame({"x": [1]}).to_csv(bad, index=False)
    with pytest.raises(ValueError):
        vm.import_structure(bad, "Rev.5", db_path=tmp_path / "b.db", reference_dir=tmp_path / "r")
    with pytest.raises(ValueError):
        vm.read_table(tmp_path / "x.exe")


def test_import_official_unsd_headers_and_hierarchical_csv(tmp_path):
    # Same layout as UNSD: one code/title row per hierarchy level.
    source = tmp_path / "ISIC_Rev5_structure.csv"
    source.write_bytes(
        'ISIC Rev 5 Code,ISIC Rev 5 Title\r\n'
        'A,Agriculture\r\n'
        '01,Crop production\r\n'
        '011,Non-perennial crops\r\n'
        '0111,Cereal growing\r\n'
        '0112,Rice growing\r\n'.encode("cp1252")
    )
    db = tmp_path / "unsd.db"
    assert vm.import_structure(source, "Rev.5", db_path=db, reference_dir=tmp_path / "refs") == 5
    df = vm.get_categories("Rev.5", db_path=db).set_index("code")
    assert df.loc["01", "parent_code"] == "A"
    assert df.loc["011", "parent_code"] == "01"
    assert df.loc["0111", "parent_code"] == "011"
    assert df.loc["0111", "section"] == "A"
    assert df.loc["01", "level"] == "division"


def test_official_unsd_file_counts_and_auto_load(tmp_path):
    from core.reference_loader import auto_load
    import shutil
    source = Path(__file__).resolve().parents[1] / "data" / "references" / "ISIC_Rev5_structure.csv"
    assert source.exists()
    ref = tmp_path / "references"
    ref.mkdir()
    shutil.copy2(source, ref / source.name)
    db = tmp_path / "official.db"
    result = auto_load(db_path=db, reference_dir=ref)
    assert result["loaded"] == 1 and result["errors"] == 0
    df = vm.get_categories("Rev.5", db_path=db)
    assert len(df) == 830
    assert df["level"].value_counts().to_dict() == {"class": 463, "group": 258, "division": 87, "section": 22}
    assert df["code"].is_unique
    assert df["section"].notna().all()


def test_invalid_structure_does_not_replace_existing_revision(tmp_path):
    good = tmp_path / "good.csv"
    SYNTHETIC.to_csv(good, index=False)
    db = tmp_path / "safe.db"
    vm.import_structure(good, "Rev.5", db_path=db, reference_dir=tmp_path / "refs")
    bad = tmp_path / "bad_unsd.csv"
    bad.write_text("ISIC Rev 5 Code,ISIC Rev 5 Title\nA,Section\n01,Division\n0111,Class without group\n", encoding="utf-8")
    import pytest
    with pytest.raises(ValueError, match="no corresponding group"):
        vm.import_structure(bad, "Rev.5", db_path=db, reference_dir=tmp_path / "refs")
    assert len(vm.get_categories("Rev.5", db_path=db)) == 5



def test_database_path_with_spaces_creates_parent_directory(tmp_path):
    from database.database import init_db

    db = tmp_path / "folder with spaces" / "portable engine.sqlite"
    init_db(db)
    assert db.exists()
