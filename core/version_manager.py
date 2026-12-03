"""Reference-data import and version management.

Official UNSD structure files and normalized reference tables are supported.
The importer recognizes one-row-per-level hierarchy exports as well as flat tables.
"""
from __future__ import annotations
import hashlib
import re
import shutil
import unicodedata
from datetime import date
from pathlib import Path
import pandas as pd
from sqlalchemy import func, select
import config
from database.database import session_scope
from database.models import ClassificationNote, Correspondence, IsicCategory, ReferenceSource

def _header_key(value: object) -> str:
    """Canonicalize a column header without depending on punctuation or accents."""
    value = unicodedata.normalize("NFKD", str(value)).encode("ascii", "ignore").decode("ascii")
    return re.sub(r"[^a-z0-9]+", "", value.lower())


_HEADER_ALIASES = {
    "code": "code", "isiccode": "code", "isicrev4code": "code", "isicrev5code": "code",
    "isicrevision4code": "code", "isicrevision5code": "code", "activitycode": "code",
    "classificationcode": "code", "title": "title", "label": "title",
    "description": "title", "isictitle": "title", "isicrev4title": "title",
    "isicrev5title": "title", "isicrevision4title": "title", "isicrevision5title": "title",
    "activitytitle": "title", "activitydescription": "title", "name": "title",
    "parentcode": "parent_code", "parent": "parent_code", "level": "level",
    "hierarchylevel": "level", "classificationlevel": "level",
}


def _canonicalize_columns(df: pd.DataFrame) -> pd.DataFrame:
    renamed = {}
    original_keys = {_header_key(col) for col in df.columns}
    df.attrs["unsd_official_headers"] = any(
        re.fullmatch(r"isic(?:revision|rev)?[45]code", key) for key in original_keys
    ) and any(re.fullmatch(r"isic(?:revision|rev)?[45]title", key) for key in original_keys)
    for col in df.columns:
        key = _header_key(col)
        target = _HEADER_ALIASES.get(key)
        # Accommodate future UNSD revision numbers while keeping recognition precise.
        if target is None and re.fullmatch(r"isic(?:revision|rev)?[45]code", key):
            target = "code"
        if target is None and re.fullmatch(r"isic(?:revision|rev)?[45]title", key):
            target = "title"
        renamed[col] = target or re.sub(r"[^a-z0-9]+", "_", str(col).strip().lower()).strip("_")
    df = df.rename(columns=renamed)
    if len(set(df.columns)) != len(df.columns):
        duplicates = sorted({c for c in df.columns if list(df.columns).count(c) > 1})
        raise ValueError(f"Several source columns map to the same field: {duplicates}")
    return df


def sha256_of(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _stored_reference_path(path, reference_dir=None) -> str:
    """Store a reference location relative to the reference root whenever possible."""
    path = Path(path).resolve()
    root = Path(reference_dir or config.REFERENCE_DIR).resolve()
    try:
        return path.relative_to(root).as_posix()
    except ValueError:
        # Fallback for external callers importing without copying into the reference root.
        return str(path)


def refresh_source_location(digest: str, kind: str, revision: str, path,
                            reference_dir=None, db_path=None) -> int:
    """Repair legacy absolute source paths when the matching file is found again."""
    stored_path = _stored_reference_path(path, reference_dir)
    with session_scope(db_path) as s:
        rows = (s.query(ReferenceSource)
                .filter_by(sha256=digest, kind=kind, revision=revision).all())
        for row in rows:
            row.stored_path = stored_path
        return len(rows)


def infer_level(code: str) -> str:
    code = code.strip()
    if code.isalpha():
        return "section"
    return {2: "division", 3: "group", 4: "class"}.get(len(code), "unknown")


def read_csv_robust(path) -> pd.DataFrame:
    """Read UNSD and spreadsheet CSV exports with common encodings and delimiters."""
    path = Path(path)
    last_error = None
    for enc in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            with open(path, encoding=enc, newline="") as f:
                sample = f.read(8192)
            try:
                import csv
                dialect = csv.Sniffer().sniff(sample, delimiters=",;\t|")
                sep = dialect.delimiter
            except csv.Error:
                first = sample.splitlines()[0] if sample else ""
                sep = max([",", ";", "\t", "|"], key=first.count)
            return pd.read_csv(path, dtype=str, sep=sep, encoding=enc, keep_default_na=True)
        except UnicodeDecodeError as exc:
            last_error = exc
    raise ValueError(f"Cannot decode the CSV file: {last_error}. Save it as UTF-8 or Windows-1252.")


def read_table(path: Path) -> pd.DataFrame:
    ext = Path(path).suffix.lower()
    if ext not in config.ALLOWED_EXTENSIONS:
        raise ValueError(f"Unsupported extension: {ext}")
    df = read_csv_robust(path) if ext in {".csv", ".txt"} else pd.read_excel(path, dtype=str)
    return _canonicalize_columns(df)


def _clean_code(value: object) -> str:
    if value is None or pd.isna(value):
        return ""
    # Do not strip punctuation or cast to numbers: leading zeroes are significant.
    return str(value).replace("\u00a0", " ").strip()


def _structure_rows(df: pd.DataFrame) -> pd.DataFrame:
    """Validate rows and reconstruct parents for UNSD's hierarchical row layout."""
    strict_hierarchy = bool(df.attrs.get("unsd_official_headers")) or "parent_code" in df.columns
    missing = {"code", "title"} - set(df.columns)
    if missing:
        raise ValueError(
            f"Missing required columns: {sorted(missing)}. Expected code/title or UNSD headers "
            "such as 'ISIC Rev 5 Code' and 'ISIC Rev 5 Title'."
        )
    df = df.copy().dropna(subset=["code", "title"])
    df["code"] = df["code"].map(_clean_code)
    df["title"] = df["title"].map(lambda x: str(x).replace("\u00a0", " ").strip() if not pd.isna(x) else "")
    df = df[(df["code"] != "") & (df["title"] != "")].reset_index(drop=True)
    if df.empty:
        raise ValueError("The reference file contains no usable code/title rows.")
    duplicates = df.loc[df["code"].duplicated(keep=False), "code"].unique().tolist()
    if duplicates:
        raise ValueError(f"Duplicate codes in file: {duplicates[:12]}")

    inferred = []
    for code in df["code"]:
        if re.fullmatch(r"[A-Za-z]", code):
            inferred.append("section")
        elif re.fullmatch(r"\d{2}", code):
            inferred.append("division")
        elif re.fullmatch(r"\d{3}", code):
            inferred.append("group")
        elif re.fullmatch(r"\d{4}", code):
            inferred.append("class")
        else:
            raise ValueError(f"Unrecognized ISIC code format: {code!r}. Expected a section letter or a 2-, 3- or 4-digit code.")

    if "level" in df.columns:
        supplied = df["level"].fillna("").astype(str).str.strip().str.lower()
        aliases = {"section": "section", "division": "division", "group": "group", "class": "class"}
        levels = [aliases.get(v, inferred[i]) if v else inferred[i] for i, v in enumerate(supplied)]
        mismatch = [(df.loc[i, "code"], levels[i], inferred[i]) for i in range(len(df)) if levels[i] != inferred[i]]
        if mismatch:
            raise ValueError(f"Level does not match code structure (code, supplied, expected): {mismatch[:8]}")
    else:
        levels = inferred
    df["level"] = levels

    # UNSD hierarchy exports are ordered: section, divisions, groups, classes.
    # Infer each row's parent from the code and the most recent section.
    known = set(df["code"])
    current_section = None
    parents = []
    for code, level in zip(df["code"], df["level"]):
        if level == "section":
            current_section = code
            parent = None
        elif level == "division":
            parent = current_section
            if not parent:
                raise ValueError(f"Division {code} appears before a section row.")
        elif level == "group":
            parent = code[:-1]
            if strict_hierarchy and parent not in known:
                raise ValueError(f"Group {code} has no corresponding division {parent} in the file.")
        else:
            parent = code[:-1]
            if strict_hierarchy and parent not in known:
                raise ValueError(f"Class {code} has no corresponding group {parent} in the file.")
        parents.append(parent)
    if "parent_code" in df.columns:
        supplied = df["parent_code"].map(_clean_code)
        # Explicit parents are honored, while blank values use the inferred UNSD parent.
        parents = [supplied.iloc[i] or parents[i] for i in range(len(df))]
        code_to_level = dict(zip(df["code"], df["level"]))
        for code, level, parent in zip(df["code"], df["level"], parents):
            expected_parent_level = {"division": "section", "group": "division", "class": "group"}.get(level)
            if expected_parent_level and parent and code_to_level.get(parent) != expected_parent_level:
                raise ValueError(f"Invalid parent {parent!r} for {level} code {code}; expected a {expected_parent_level}.")
    df["parent_code"] = parents
    return df


def import_structure(path, revision: str, source_url: str = "", version_label: str = "",
                     db_path=None, reference_dir=None, store: bool = True) -> int:
    """Import a normalized or official UNSD one-row-per-level ISIC structure."""
    if revision not in config.SUPPORTED_REVISIONS:
        raise ValueError(f"Unsupported revision: {revision}")
    path = Path(path)
    df = _structure_rows(read_table(path))
    stored = path
    if store:
        ref_dir = Path(reference_dir or config.REFERENCE_DIR) / revision.replace(".", "")
        ref_dir.mkdir(parents=True, exist_ok=True)
        stored = ref_dir / path.name
        if stored.resolve() != path.resolve():
            if stored.exists():
                if sha256_of(stored) != sha256_of(path):
                    raise FileExistsError(f"Reference file already stored: {stored.name}")
            else:
                shutil.copy2(path, stored)
    digest = sha256_of(stored)
    with session_scope(db_path) as s:
        src = ReferenceSource(revision=revision, kind="structure", file_name=path.name,
                              stored_path=_stored_reference_path(stored, reference_dir), source_url=source_url,
                              version_label=version_label, sha256=digest,
                              rows_imported=len(df), downloaded_on=str(date.today()))
        s.add(src)
        s.flush()
        s.query(ClassificationNote).filter(ClassificationNote.category_id.in_(
            select(IsicCategory.id).where(IsicCategory.revision == revision))).delete(synchronize_session=False)
        s.query(IsicCategory).filter_by(revision=revision).delete()
        for row in df.itertuples(index=False):
            code, title, level, parent = row.code, row.title, row.level, row.parent_code
            s.add(IsicCategory(revision=revision, code=code, title=title,
                               level=level, parent_code=parent or None, source_id=src.id,
                               division=code[:2] if code[:2].isdigit() else None))
        s.flush()
        cats = {c.code: c for c in s.query(IsicCategory).filter_by(revision=revision)}
        for c in cats.values():
            node, seen = c, 0
            while node is not None and node.level != "section" and seen < 5:
                node = cats.get(node.parent_code)
                seen += 1
            c.section = node.code if node is not None and node.level == "section" else None
    return len(df)


def _corr_col(df: pd.DataFrame, rev: str, explicit: str):
    """Find the numeric code column for one revision, never the 'including section' variant."""
    digit = rev.replace("Rev.", "")
    keyed = {_header_key(c): c for c in df.columns}
    preferred = (_header_key(explicit), f"isicrev{digit}code", f"isicrevision{digit}code",
                 f"rev{digit}code")
    for key in preferred:
        if key in keyed:
            return keyed[key]
    candidates = []
    for key, original in keyed.items():
        if digit in key and "code" in key and not any(x in key for x in
                ("includingsection", "withsection", "partial", "title", "description")):
            candidates.append(original)
    return candidates[0] if len(candidates) == 1 else None


def _corr_optional_col(df: pd.DataFrame, predicate):
    return next((c for c in df.columns if predicate(_header_key(c))), None)


def _corr_text(value):
    if value is None or pd.isna(value):
        return None
    value = str(value).replace("\u00a0", " ").strip()
    return value or None


def import_correspondence(path, from_rev: str, to_rev: str, db_path=None,
                          reference_dir=None, store: bool = True) -> int:
    """Import UNSD class-level correspondence, preserving GSIM metadata and section-prefixed codes.

    Supports the official workbook (numeric code + code including section + titles + GSIM
    change type/description) and compact normalized files (from_code/to_code).
    """
    path = Path(path)
    if path.suffix.lower() not in config.ALLOWED_EXTENSIONS:
        raise ValueError(f"Unsupported extension: {path.suffix}")
    raw = read_csv_robust(path) if path.suffix.lower() in {".csv", ".txt"} else pd.read_excel(path, dtype=str)
    if raw.empty:
        raise ValueError("The correspondence file contains no data rows.")
    fc = _corr_col(raw, from_rev, "from_code")
    tc = _corr_col(raw, to_rev, "to_code")
    if not fc or not tc or fc == tc:
        raise ValueError(
            f"Cannot identify separate numeric code columns for {from_rev} and {to_rev}. "
            f"Expected e.g. 'ISIC Rev. 4 Code' and 'ISIC Rev. 5 Code'; "
            f"available columns: {list(raw.columns)}"
        )

    from_digit, to_digit = from_rev.replace("Rev.", ""), to_rev.replace("Rev.", "")
    fs = _corr_optional_col(raw, lambda k: from_digit in k and "code" in k and
                            ("includingsection" in k or "withsection" in k))
    ts = _corr_optional_col(raw, lambda k: to_digit in k and "code" in k and
                            ("includingsection" in k or "withsection" in k))
    ft = _corr_optional_col(raw, lambda k: from_digit in k and "title" in k)
    tt = _corr_optional_col(raw, lambda k: to_digit in k and "title" in k)
    ct = _corr_optional_col(raw, lambda k: "change" in k and "type" in k)
    desc = _corr_optional_col(raw, lambda k: "description" in k and "change" in k)

    records = []
    for _, row in raw.iterrows():
        f, t = _corr_text(row.get(fc)), _corr_text(row.get(tc))
        if not f or not t:
            continue
        if not re.fullmatch(r"\d{4}", f) or not re.fullmatch(r"\d{4}", t):
            raise ValueError(f"Correspondence codes must be four-digit class codes: {f!r} → {t!r}.")
        records.append({
            "from_code": f, "to_code": t,
            "from_code_with_section": _corr_text(row.get(fs)) if fs else None,
            "to_code_with_section": _corr_text(row.get(ts)) if ts else None,
            "from_title": _corr_text(row.get(ft)) if ft else None,
            "to_title": _corr_text(row.get(tt)) if tt else None,
            "change_type": _corr_text(row.get(ct)) if ct else None,
            "change_description": _corr_text(row.get(desc)) if desc else None,
        })
    if not records:
        raise ValueError("No valid four-digit correspondence pairs were found.")
    pair_keys = [(r["from_code"], r["to_code"]) for r in records]
    if len(pair_keys) != len(set(pair_keys)):
        raise ValueError("The correspondence file contains duplicate source/target pairs.")

    # The official UNSD table is expected to be complete in both directions.
    official_layout = bool(fs and ts and ft and tt and ct and desc)
    with session_scope(db_path) as s:
        from_codes = {x[0] for x in s.query(IsicCategory.code).filter_by(revision=from_rev, level="class")}
        to_codes = {x[0] for x in s.query(IsicCategory.code).filter_by(revision=to_rev, level="class")}
        if not from_codes or not to_codes:
            raise ValueError(f"Install both {from_rev} and {to_rev} structures before importing correspondence.")
        unknown_from = sorted({r["from_code"] for r in records} - from_codes)
        unknown_to = sorted({r["to_code"] for r in records} - to_codes)
        if unknown_from or unknown_to:
            raise ValueError(
                f"Correspondence contains codes absent from the installed structures. "
                f"{from_rev}: {unknown_from[:8]}; {to_rev}: {unknown_to[:8]}."
            )
        if official_layout:
            missing_from = sorted(from_codes - {r["from_code"] for r in records})
            missing_to = sorted(to_codes - {r["to_code"] for r in records})
            if missing_from or missing_to:
                raise ValueError(
                    "The official correspondence table does not cover every class in both revisions. "
                    f"Missing {from_rev}: {missing_from[:8]}; missing {to_rev}: {missing_to[:8]}."
                )

        # Replace only after every validation has passed; a failed import leaves the previous table intact.
        s.query(Correspondence).filter_by(from_revision=from_rev, to_revision=to_rev).delete()
        stored = path
        if store:
            ref_dir = Path(reference_dir or config.REFERENCE_DIR) / "correspondence"
            ref_dir.mkdir(parents=True, exist_ok=True)
            stored = ref_dir / path.name
            if stored.resolve() != path.resolve():
                if stored.exists() and sha256_of(stored) != sha256_of(path):
                    raise FileExistsError(f"A different correspondence file named {stored.name} is already stored.")
                if not stored.exists():
                    shutil.copy2(path, stored)
        src = ReferenceSource(revision=f"{from_rev}->{to_rev}", kind="correspondence",
                              file_name=path.name,
                              stored_path=_stored_reference_path(stored, reference_dir),
                              sha256=sha256_of(stored), rows_imported=len(records),
                              downloaded_on=str(date.today()))
        s.add(src)
        s.flush()
        for r in records:
            s.add(Correspondence(
                from_revision=from_rev, from_code=r["from_code"],
                to_revision=to_rev, to_code=r["to_code"],
                from_code_with_section=r["from_code_with_section"],
                to_code_with_section=r["to_code_with_section"],
                from_title=r["from_title"], to_title=r["to_title"],
                change_type=r["change_type"], change_description=r["change_description"],
                source_id=src.id
            ))
    return len(records)


NOTE_TYPES = ("explanatory", "includes", "excludes")


def _note_kind(name: str):
    c = str(name).strip().lower()
    if "exclud" in c:
        return "excludes"
    if "includ" in c:
        return "includes"
    if "explanat" in c or c in ("note", "notes"):
        return "explanatory"
    return None


def import_notes(path, revision: str, db_path=None, reference_dir=None, store: bool = True) -> dict:
    """Import explanatory notes / inclusions / exclusions for an installed revision.
    Long format: code, note_type, text.  Wide format: code + columns whose names contain
    'includes', 'excludes' or 'explanatory'/'notes'. Multi-line cells become one note per line.
    Replaces previously imported notes of that revision."""
    path = Path(path)
    df = read_table(path)
    if "code" not in df.columns:
        raise ValueError("A 'code' column is required.")
    df["code"] = df["code"].astype(str).str.strip().str.replace(".", "", regex=False)
    pairs = []  # (code, kind, text)
    if "note_type" in df.columns:
        tcol = next((c for c in ("text", "note", "notes", "content") if c in df.columns), None)
        if not tcol:
            raise ValueError("Long format needs a 'text' column.")
        for code, nt, txt in zip(df["code"], df["note_type"], df[tcol]):
            kind = _note_kind(nt)
            if kind and isinstance(txt, str):
                pairs.append((code, kind, txt))
    else:
        cols = {c: _note_kind(c) for c in df.columns if c != "code"}
        cols = {c: k for c, k in cols.items() if k}
        if not cols:
            raise ValueError("No notes columns found (expected e.g. includes, excludes, explanatory_notes).")
        for c, kind in cols.items():
            pairs += [(code, kind, txt) for code, txt in zip(df["code"], df[c]) if isinstance(txt, str)]
    stored = path
    if store:
        ref_dir = Path(reference_dir or config.REFERENCE_DIR) / revision.replace(".", "")
        ref_dir.mkdir(parents=True, exist_ok=True)
        stored = ref_dir / path.name
        if stored.resolve() != path.resolve():
            if stored.exists() and sha256_of(stored) != sha256_of(path):
                raise FileExistsError(f"A different reference file named {stored.name} is already stored.")
            if not stored.exists():
                shutil.copy2(path, stored)
    unknown, n, with_notes = set(), 0, set()
    with session_scope(db_path) as s:
        ids = {c.code: c.id for c in s.query(IsicCategory).filter_by(revision=revision)}
        if not ids:
            raise ValueError(f"Install the ISIC {revision} structure before importing its notes.")
        s.query(ClassificationNote).filter(ClassificationNote.category_id.in_(
            select(IsicCategory.id).where(IsicCategory.revision == revision))).delete(synchronize_session=False)
        for code, kind, txt in pairs:
            if code not in ids:
                unknown.add(code)
                continue
            for line in txt.replace("\r", "\n").split("\n"):
                line = line.strip(" -•*\t")
                if line:
                    s.add(ClassificationNote(category_id=ids[code], note_type=kind, text=line))
                    n += 1
                    with_notes.add(code)
        s.add(ReferenceSource(revision=revision, kind="notes", file_name=path.name, stored_path=_stored_reference_path(stored, reference_dir),
                              sha256=sha256_of(stored), rows_imported=n, downloaded_on=str(date.today())))
    return {"notes_imported": n, "categories_with_notes": len(with_notes), "unknown_codes": sorted(unknown)[:50],
            "unknown_count": len(unknown)}


def notes_count(revision: str, db_path=None) -> int:
    with session_scope(db_path) as s:
        return (s.query(ClassificationNote).join(IsicCategory, IsicCategory.id == ClassificationNote.category_id)
                .filter(IsicCategory.revision == revision).count())


def load_correspondence(from_rev="Rev.4", to_rev="Rev.5", db_path=None) -> pd.DataFrame:
    with session_scope(db_path) as s:
        rows = [(c.from_code, c.to_code, c.partial_flag, c.from_code_with_section,
                 c.to_code_with_section, c.from_title, c.to_title, c.change_type,
                 c.change_description)
                for c in s.query(Correspondence).filter_by(from_revision=from_rev, to_revision=to_rev)]
    return pd.DataFrame(rows, columns=[
        "from_code", "to_code", "partial", "from_code_with_section", "to_code_with_section",
        "from_title", "to_title", "change_type", "change_description"
    ])


COMPARE_COLUMNS = [
    "Rev4_Code", "Rev4_Title", "Rev5_Code", "Rev5_Title", "Change_Type", "Basis", "Level",
    "GSIM_Change_Type", "Official_Change_Description",
    "Rev4_Code_with_Section", "Rev5_Code_with_Section"
]
LEVEL_LEN = {"division": 2, "group": 3, "class": 4}


def compare_revisions(db_path=None, from_rev="Rev.4", to_rev="Rev.5", level: str = "class") -> pd.DataFrame:
    """Compare two revisions using the official class-level correspondence when available.

    Higher hierarchy levels are derived from class-level pairs. GSIM change types and
    explanatory descriptions from the UNSD workbook are retained in the result.
    """
    from utils.text_cleaner import normalize_text as nt
    if level not in ("section", "division", "group", "class"):
        raise ValueError("level must be section, division, group or class")
    a, b = get_categories(from_rev, level, db_path), get_categories(to_rev, level, db_path)
    if a.empty or b.empty:
        raise ValueError(f"Both revisions must be installed with {level}-level categories in Reference Data.")
    ta, tb = dict(zip(a.code, a.title)), dict(zip(b.code, b.title))
    corr = load_correspondence(from_rev, to_rev, db_path)
    rows = []
    if corr.empty:
        basis = "Code-based (no official correspondence installed)"
        for code in sorted(set(ta) | set(tb)):
            if code in ta and code in tb:
                ct = "Unchanged" if nt(ta[code]) == nt(tb[code]) else "Title changed"
            else:
                ct = f"Only in {from_rev}" if code in ta else f"Only in {to_rev}"
            rows.append((code if code in ta else None, ta.get(code), code if code in tb else None,
                         tb.get(code), ct, basis, level, None, None, None, None))
    else:
        basis = "Official correspondence" + ("" if level == "class" else " (derived from class-level pairs)")
        ca, cb = get_categories(from_rev, "class", db_path), get_categories(to_rev, "class", db_path)
        sa, sb = dict(zip(ca.code, ca.section)), dict(zip(cb.code, cb.section))

        def anc(code, sec):
            if level == "section":
                return sec.get(code)
            return code if level == "class" else code[:LEVEL_LEN[level]]

        edges = []
        for rec in corr.to_dict("records"):
            f, t = anc(rec["from_code"], sa), anc(rec["to_code"], sb)
            if f and t:
                edges.append((f, t, rec))
        f2t, t2f = {}, {}
        meta_by_pair = {}
        for f, t, rec in edges:
            f2t.setdefault(f, set()).add(t)
            t2f.setdefault(t, set()).add(f)
            meta_by_pair.setdefault((f, t), []).append(rec)

        
        def metadata(f, t):
            records = meta_by_pair.get((f, t), [])

            def join_unique(key):
                vals = []

                for r in records:
                    val = _corr_text(r.get(key))

                    if val is not None and val not in vals:
                       vals.append(val)

                return " | ".join(vals) if vals else None

            if level == "class":
                return (join_unique("change_type"),
                        join_unique("change_description"),
                        join_unique("from_code_with_section"),
                        join_unique("to_code_with_section"))


            return (join_unique("change_type"), None, None, None)


        for f in sorted(ta):
            tos = sorted(f2t.get(f, []))
            if not tos:
                rows.append((f, ta[f], None, None, "Discontinued", basis, level, None, None, None, None))
            elif len(tos) == 1:
                t = tos[0]
                if len(t2f[t]) > 1:
                    ct = "Merged"
                elif t == f:
                    ct = "Unchanged" if nt(ta[f]) == nt(tb.get(t, "")) else "Title changed"
                else:
                    ct = "Renumbered"
                gsim, description, fsec, tsec = metadata(f, t)
                rows.append((f, ta[f], t, tb.get(t), ct, basis, level, gsim, description, fsec, tsec))
            else:
                ct = "Many-to-many" if any(len(t2f[t]) > 1 for t in tos) else "Split"
                for t in tos:
                    gsim, description, fsec, tsec = metadata(f, t)
                    rows.append((f, ta[f], t, tb.get(t), ct, basis, level, gsim, description, fsec, tsec))
        rows.extend((None, None, t, tb[t], "New", basis, level, None, None, None, None)
                    for t in sorted(tb) if t not in t2f)
    return pd.DataFrame(rows, columns=COMPARE_COLUMNS)


def get_hierarchy_path(revision: str, code: str, db_path=None) -> list[dict]:
    """Return the official hierarchy path from section to the requested ISIC code."""
    cats = get_categories(revision, db_path=db_path)
    by_code = {str(r.code): {"code": str(r.code), "title": r.title, "level": r.level,
                             "parent_code": r.parent_code}
               for r in cats.itertuples(index=False)}
    if code not in by_code:
        return []
    path, current, seen = [], code, set()
    while current and current in by_code and current not in seen:
        seen.add(current)
        row = by_code[current]
        path.append(row)
        current = row["parent_code"]
    path.reverse()
    return path


def explore_code_correspondence(revision: str, code: str, db_path=None) -> pd.DataFrame:
    """Explore official class-level links for a code at any hierarchy level.

    For section/division/group inputs, all descendant classes are expanded. The
    relationship label (one-to-one/split/merge/many-to-many) is computed from the
    official class-level edge cardinalities; GSIM labels and descriptions remain
    verbatim source metadata and are not inferred.
    """
    if revision not in ("Rev.4", "Rev.5"):
        raise ValueError("revision must be Rev.4 or Rev.5")
    if not code or not code_exists(revision, code, db_path):
        return pd.DataFrame(columns=[
            "Selected_Code", "Selected_Title", "Source_Code", "Source_Title",
            "Target_Code", "Target_Title", "Relationship", "GSIM_Change_Type",
            "Official_Change_Description", "Source_Code_with_Section", "Target_Code_with_Section"
        ])

    selected = get_categories(revision, db_path=db_path)
    selected_row = selected[selected.code == code].iloc[0]
    classes = get_categories(revision, "class", db_path)
    if selected_row.level == "section":
        descendant_codes = set(classes.loc[classes.section == code, "code"])
    elif selected_row.level == "class":
        descendant_codes = {code}
    else:
        descendant_codes = set(classes.loc[classes.code.str.startswith(code), "code"])

    corr = load_correspondence(db_path=db_path)
    reverse = revision == "Rev.5"
    own_col, other_col = ("to_code", "from_code") if reverse else ("from_code", "to_code")
    selected_edges = corr[corr[own_col].isin(descendant_codes)].copy()
    if selected_edges.empty:
        return pd.DataFrame(columns=[
            "Selected_Code", "Selected_Title", "Source_Code", "Source_Title",
            "Target_Code", "Target_Title", "Relationship", "GSIM_Change_Type",
            "Official_Change_Description", "Source_Code_with_Section", "Target_Code_with_Section"
        ])

    from_counts = corr.groupby("from_code")["to_code"].nunique().to_dict()
    to_counts = corr.groupby("to_code")["from_code"].nunique().to_dict()
    rev4 = get_categories("Rev.4", "class", db_path)
    rev5 = get_categories("Rev.5", "class", db_path)
    title4, title5 = dict(zip(rev4.code, rev4.title)), dict(zip(rev5.code, rev5.title))
    rows = []
    for rec in selected_edges.to_dict("records"):
        f, t = rec["from_code"], rec["to_code"]
        nf, ntarget = from_counts.get(f, 0), to_counts.get(t, 0)
        if nf > 1 and ntarget > 1:
            relation = "Many-to-many"
        elif nf > 1:
            relation = "Split"
        elif ntarget > 1:
            relation = "Merge"
        else:
            relation = "One-to-one"
        source_code, target_code = (t, f) if reverse else (f, t)
        source_title, target_title = (title5.get(t), title4.get(f)) if reverse else (title4.get(f), title5.get(t))
        source_pref, target_pref = (rec.get("to_code_with_section"), rec.get("from_code_with_section")) if reverse else (rec.get("from_code_with_section"), rec.get("to_code_with_section"))
        rows.append({
            "Selected_Code": code, "Selected_Title": selected_row.title,
            "Source_Code": source_code, "Source_Title": source_title,
            "Target_Code": target_code, "Target_Title": target_title,
            "Relationship": relation, "GSIM_Change_Type": rec.get("change_type"),
            "Official_Change_Description": rec.get("change_description"),
            "Source_Code_with_Section": source_pref, "Target_Code_with_Section": target_pref,
        })
    return pd.DataFrame(rows).sort_values(["Source_Code", "Target_Code"]).reset_index(drop=True)


def installed_revisions(db_path=None) -> dict:
    with session_scope(db_path) as s:
        rows = s.execute(select(IsicCategory.revision, func.count()).group_by(IsicCategory.revision)).all()
    return {rev: n for rev, n in rows}


def get_categories(revision: str, level: str | None = None, db_path=None) -> pd.DataFrame:
    with session_scope(db_path) as s:
        q = s.query(IsicCategory).filter_by(revision=revision)
        if level:
            q = q.filter_by(level=level)
        rows = [(c.code, c.title, c.level, c.parent_code, c.section) for c in q.order_by(IsicCategory.code)]
    return pd.DataFrame(rows, columns=["code", "title", "level", "parent_code", "section"])


def code_exists(revision: str, code: str, db_path=None, expected_level: str | None = None) -> bool:
    """Check a code, optionally requiring a specific hierarchy level (e.g. class)."""
    with session_scope(db_path) as s:
        q = s.query(IsicCategory).filter_by(revision=revision, code=code)
        if expected_level:
            q = q.filter_by(level=expected_level)
        return q.first() is not None


def list_sources(db_path=None) -> pd.DataFrame:
    with session_scope(db_path) as s:
        rows = [(r.revision, r.kind, r.file_name, r.version_label, r.source_url,
                 r.downloaded_on, r.rows_imported, r.sha256, r.stored_path, r.imported_at)
                for r in s.query(ReferenceSource).order_by(ReferenceSource.id)]
    return pd.DataFrame(rows, columns=["revision", "kind", "file", "version", "url",
                                       "downloaded", "rows", "sha256", "stored_path", "imported_at"])
