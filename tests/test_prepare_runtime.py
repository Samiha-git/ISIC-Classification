from pathlib import Path


def test_runtime_seed_copies_reference_files_only_when_missing(tmp_path, monkeypatch):
    import config
    from security import prepare_runtime as runtime

    bundle = tmp_path / "bundle" / "data" / "references"
    bundle.mkdir(parents=True)
    (bundle / "ISIC_Rev5_structure.csv").write_text("code,title\n01,Test\n", encoding="utf-8")
    data = tmp_path / "persistent"
    monkeypatch.setattr(config, "DATA_DIR", data)
    monkeypatch.setattr(config, "REFERENCE_DIR", data / "references")
    monkeypatch.setattr(config, "UPLOAD_DIR", data / "uploads")
    monkeypatch.setattr(config, "BASE_DIR", tmp_path / "bundle")
    monkeypatch.setattr(config, "ALLOWED_EXTENSIONS", {".csv"})

    runtime.prepare_runtime()
    target = data / "references" / "ISIC_Rev5_structure.csv"
    assert target.read_text(encoding="utf-8").startswith("code,title")
    target.write_text("code,title\n02,Keep\n", encoding="utf-8")
    runtime.prepare_runtime()
    assert "02,Keep" in target.read_text(encoding="utf-8")
