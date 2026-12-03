"""Automatic loading of reference files placed in the reference folder (data/references/).

Files are recognised by name (or sub-folder): the revision must appear as Rev4/Rev5/ISIC4/ISIC5...
  structure       ISIC_Rev5_structure.csv, ISIC_Rev4_structure.txt, Rev4.xlsx (code, title)
  notes           ISIC_Rev5_notes.csv, ..._explanatory_notes.xlsx
  correspondence  ISIC_Rev4_to_Rev5_correspondence.xlsx
A file is (re)loaded only when new or modified (SHA-256), so starting the app is cheap and idempotent."""
from __future__ import annotations
import re
from pathlib import Path
import config
from core import version_manager as vm
from database.database import session_scope
from database.models import ReferenceSource

_REV = re.compile(r"(?:rev(?:ision)?\.?[_\-\s]?|isic[_\-\s]?(?:rev\.?[_\-\s]?)?)([45])(?!\d)")
_CORR = re.compile(r"corresp|concord|crosswalk|(?:^|[_\-\s.])(?:to|vs)(?:[_\-\s.]|$)"
                   r"|rev\.?[_\-\s]?4.*rev\.?[_\-\s]?5|isic[_\-\s]?4.*isic[_\-\s]?5")
_NOTES = re.compile(r"note|explanat")
PAIR = "Rev.4->Rev.5"


def detect(path: Path, base: Path) -> tuple[str, str | None]:
    rel = path.relative_to(base)
    text = "_".join([*(p.lower() for p in rel.parts[:-1]), path.stem.lower()])
    if _CORR.search(text):
        return "correspondence", PAIR
    revs = sorted(set(_REV.findall(text)))
    return ("notes" if _NOTES.search(text) else "structure"), (f"Rev.{revs[0]}" if len(revs) == 1 else None)


def discover(base: Path) -> list[tuple[Path, str, str | None]]:
    out = []
    for p in sorted(base.rglob("*")):
        if p.is_file() and p.suffix.lower() in config.ALLOWED_EXTENSIONS and not p.name.startswith(("~$", ".")):
            out.append((p, *detect(p, base)))
    return out


def _known(digest: str, kind: str, rev: str, db_path) -> bool:
    with session_scope(db_path) as s:
        return s.query(ReferenceSource).filter_by(sha256=digest, kind=kind, revision=rev).first() is not None


def auto_load(db_path=None, reference_dir=None) -> dict:
    base = Path(reference_dir or config.REFERENCE_DIR)
    base.mkdir(parents=True, exist_ok=True)
    found = discover(base)
    # Resolve duplicate copies deterministically. Identical files are represented once,
    # preferring the shallowest path (the canonical root of data/references). If contents
    # differ, keep the most recently modified candidate and report the others as ignored.
    newest = {}
    duplicate_of = {}
    digests = {}
    for p, kind, rev in found:
        if not rev:
            continue
        key = (kind, rev)
        digest = vm.sha256_of(p)
        digests[p] = digest
        if key not in newest:
            newest[key] = p
            continue
        current = newest[key]
        if digest == digests.get(current):
            preferred = min((current, p), key=lambda x: (len(x.relative_to(base).parts), str(x).lower()))
            other = p if preferred == current else current
            newest[key] = preferred
            duplicate_of[other] = preferred
        elif p.stat().st_mtime > current.stat().st_mtime:
            newest[key] = p
    order = {"structure": 0, "notes": 1, "correspondence": 2}
    rows, forced, loaded = [], set(), 0
    for p, kind, rev in sorted(found, key=lambda t: (order[t[1]], str(t[0]))):
        row = {"file": str(p.relative_to(base)), "kind": kind, "revision": rev, "status": "", "detail": ""}
        try:
            if rev is None:
                row.update(status="unrecognized", detail="the file name must contain Rev4 or Rev5 (e.g. ISIC_Rev5_structure.csv)")
            elif p in duplicate_of:
                row.update(status="duplicate", detail=f"identical content to {duplicate_of[p].relative_to(base)}; kept one canonical copy")
            elif newest[(kind, rev)] != p:
                row.update(status="ignored", detail="a more recent file exists for the same content")
            else:
                digest = vm.sha256_of(p)
                installed = vm.installed_revisions(db_path)
                if kind == "structure":
                    if rev in installed and _known(digest, kind, rev, db_path):
                        vm.refresh_source_location(digest, kind, rev, p,
                                                   reference_dir=base, db_path=db_path)
                        row["status"] = "already loaded"
                    else:
                        n = vm.import_structure(p, rev, version_label=f"auto:{p.name}", db_path=db_path,
                                                reference_dir=base, store=False)
                        forced.add(rev)
                        loaded += 1
                        row.update(status="loaded", detail=f"{n} categories")
                elif kind == "notes":
                    if rev not in installed:
                        row.update(status="skipped", detail=f"import the {rev} structure first")
                    elif _known(digest, kind, rev, db_path) and rev not in forced:
                        vm.refresh_source_location(digest, kind, rev, p,
                                                   reference_dir=base, db_path=db_path)
                        row["status"] = "already loaded"
                    else:
                        r = vm.import_notes(p, rev, db_path=db_path, reference_dir=base, store=False)
                        loaded += 1
                        row.update(status="loaded", detail=f"{r['notes_imported']} notes")
                else:
                    if not {"Rev.4", "Rev.5"} <= set(installed):
                        row.update(status="skipped", detail="import both structures (Rev.4 and Rev.5) first")
                    elif _known(digest, kind, PAIR, db_path):
                        vm.refresh_source_location(digest, kind, PAIR, p,
                                                   reference_dir=base, db_path=db_path)
                        row["status"] = "already loaded"
                    else:
                        n = vm.import_correspondence(p, "Rev.4", "Rev.5",
                                                     db_path=db_path,
                                                     reference_dir=base,
                                                     store=False)
                        loaded += 1
                        row.update(status="loaded", detail=f"{n} pairs")
        except Exception as e:  # one bad file must not block the others
            row.update(status="error", detail=str(e)[:200])
        rows.append(row)
    return {"folder": str(base), "files": rows, "loaded": loaded,
            "unrecognized": sum(r["status"] == "unrecognized" for r in rows),
            "errors": sum(r["status"] == "error" for r in rows)}
