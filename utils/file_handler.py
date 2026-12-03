"""Validated reading of uploaded datasets."""
from pathlib import Path
import pandas as pd
import config

MAX_MB = 100


def read_dataset(file_or_path, name: str | None = None) -> pd.DataFrame:
    name = name or getattr(file_or_path, "name", str(file_or_path))
    ext = Path(name).suffix.lower()
    if ext not in config.ALLOWED_EXTENSIONS:
        raise ValueError(f"Unsupported file type '{ext}'. Allowed: {sorted(config.ALLOWED_EXTENSIONS)}")
    size = getattr(file_or_path, "size", None)
    if size and size > MAX_MB * 1024 * 1024:
        raise ValueError(f"File larger than {MAX_MB} MB.")
    if ext in {".csv", ".txt"}:
        try:
            df = pd.read_csv(file_or_path, dtype=str, sep=None, engine="python", encoding="utf-8-sig")
        except UnicodeDecodeError:
            if hasattr(file_or_path, "seek"):
                file_or_path.seek(0)
            df = pd.read_csv(file_or_path, dtype=str, sep=None, engine="python", encoding="latin-1")
    else:
        df = pd.read_excel(file_or_path, dtype=str)
    if df.empty:
        raise ValueError("The file contains no rows.")
    df.columns = [str(c).strip() for c in df.columns]
    return df
