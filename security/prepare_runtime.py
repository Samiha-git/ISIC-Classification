"""Prepare persistent runtime folders and seed reference files on first deploy."""
from __future__ import annotations
import shutil
from pathlib import Path
import config


def prepare_runtime() -> None:
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    config.REFERENCE_DIR.mkdir(parents=True, exist_ok=True)
    config.UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    bundled = config.BASE_DIR / "data" / "references"
    if bundled.resolve() == config.REFERENCE_DIR.resolve() or not bundled.exists():
        return
    for source in bundled.rglob("*"):
        if not source.is_file() or source.suffix.lower() not in config.ALLOWED_EXTENSIONS:
            continue
        relative = source.relative_to(bundled)
        target = config.REFERENCE_DIR / relative
        if not target.exists():
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, target)
