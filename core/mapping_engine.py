"""National -> ISIC mapping engine (v0.3). Independent of Streamlit.

Layers used: official correspondence table (if supplied), exact / fuzzy / TF-IDF matching via
ClassificationEngine, then expert validation. The semantic layer is not implemented.
Mapping types are HEURISTIC proposals for expert review, never official decisions."""
from __future__ import annotations
import pandas as pd
import core.classification_engine as ce
from core.classification_engine import ClassificationEngine
from core.text_processor import tokenize
from database.database import session_scope
from database.models import Classification, MappingResult, NationalCategory

ONE_TO_ONE, ONE_TO_MANY, MANY_TO_ONE = "One-to-one", "One-to-many", "Many-to-one"
PARTIAL, CLOSE, NONE_ = "Partial correspondence", "Close correspondence", "No correspondence identified"
MAPPING_TYPES = [ONE_TO_ONE, ONE_TO_MANY, MANY_TO_ONE, PARTIAL, CLOSE, NONE_]
MAP_COLUMNS = ["National_Code", "National_Title", "ISIC_Version", "ISIC_Code", "ISIC_Title",
               "Mapping_Type", "Similarity_Score", "Mapping_Rationale", "Validation_Status", "Expert_Comments"]
ONE_TO_MANY_MARGIN = 0.10


# ----------------------------------------------------------------- national classifications
def save_national(df: pd.DataFrame, name: str, version: str, code_col: str, title_col: str,
                  notes_col=None, level_col=None, parent_col=None, db_path=None) -> int:
    d = df.copy()
    d[code_col] = d[code_col].astype(str).str.strip()
    d = d[d[code_col].ne("") & d[title_col].notna()]
    if d[code_col].duplicated().any():
        dup = d[code_col][d[code_col].duplicated()].unique()[:5]
        raise ValueError(f"Duplicate national codes (e.g. {list(dup)}). Codes must be unique.")
    if not name.strip():
        raise ValueError("A name for the national classification is required.")
    get = lambda r, c: (None if not c or r[c] != r[c] else r[c])
    with session_scope(db_path) as s:
        cl = s.query(Classification).filter_by(name=name.strip(), version=version.strip() or "n/a").first()
        if cl is None:
            cl = Classification(name=name.strip(), version=version.strip() or "n/a", kind="national")
            s.add(cl)
            s.flush()
        s.query(NationalCategory).filter_by(classification_id=cl.id).delete()
        for _, r in d.iterrows():
            s.add(NationalCategory(classification_id=cl.id, code=r[code_col], title=str(r[title_col]).strip(),
                                   notes=get(r, notes_col), level=get(r, level_col), parent_code=get(r, parent_col)))
        return cl.id


def list_national(db_path=None) -> pd.DataFrame:
    with session_scope(db_path) as s:
        rows = [(c.id, c.name, c.version, s.query(NationalCategory).filter_by(classification_id=c.id).count())
                for c in s.query(Classification).filter_by(kind="national")]
    return pd.DataFrame(rows, columns=["id", "name", "version", "n_codes"])


def load_national(classification_id: int, db_path=None) -> pd.DataFrame:
    with session_scope(db_path) as s:
        rows = [(n.code, n.title, n.notes, n.level, n.parent_code) for n in
                s.query(NationalCategory).filter_by(classification_id=classification_id)]
    return pd.DataFrame(rows, columns=["code", "title", "notes", "level", "parent_code"])


# ----------------------------------------------------------------- mapping
def _row(code, title, rev, isic, isic_title, mtype, score, why, status="suggested"):
    return {"National_Code": code, "National_Title": title, "ISIC_Version": rev, "ISIC_Code": isic,
            "ISIC_Title": isic_title, "Mapping_Type": mtype, "Similarity_Score": score,
            "Mapping_Rationale": why, "Validation_Status": status, "Expert_Comments": None}


def _from_official(nat, official, rev, titles, code_col, title_col) -> tuple[list, set]:
    off = official.copy()
    off.columns = [c.strip().lower() for c in off.columns]
    if not {"national_code", "isic_code"} <= set(off.columns):
        raise ValueError("Official table needs columns: national_code, isic_code")
    off["national_code"] = off["national_code"].astype(str).str.strip()
    off["isic_code"] = off["isic_code"].astype(str).str.strip().str.replace(".", "", regex=False)
    per_nat = off.groupby("national_code")["isic_code"].apply(list).to_dict()
    per_isic = off.groupby("isic_code")["national_code"].nunique().to_dict()
    ntitle = dict(zip(nat[code_col].astype(str).str.strip(), nat[title_col]))
    rows, done = [], set()
    for ncode, isics in per_nat.items():
        if ncode not in ntitle:
            continue
        done.add(ncode)
        for ic in isics:
            if ic not in titles:
                rows.append(_row(ncode, ntitle[ncode], rev, ic, None, NONE_, None,
                                 f"Official table lists '{ic}', which does not exist in ISIC {rev}.", "invalid"))
                continue
            mt = ONE_TO_MANY if len(isics) > 1 else (MANY_TO_ONE if per_isic[ic] > 1 else ONE_TO_ONE)
            rows.append(_row(ncode, ntitle[ncode], rev, ic, titles[ic], mt, None,
                             "Official correspondence table supplied by the user.", "official"))
    return rows, done


def map_national(engine: ClassificationEngine, nat: pd.DataFrame, code_col: str, title_col: str,
                 titles: dict, language: str = "en", top_k: int = 3, min_score: float | None = None,
                 official: pd.DataFrame | None = None, notes_col: str | None = None,
                 progress=None) -> pd.DataFrame:
    min_score = ce.MEDIUM_SCORE if min_score is None else min_score
    rev = engine.revision
    rows, done = ([], set())
    if official is not None and len(official):
        rows, done = _from_official(nat, official, rev, titles, code_col, title_col)
    todo = nat[~nat[code_col].astype(str).str.strip().isin(done)]
    texts = [(f"{t} {n}" if notes_col and n == n and n else str(t))
             for t, n in zip(todo[title_col], todo[notes_col] if notes_col else [None] * len(todo))]
    outs = engine.classify_many(texts, language, top_k, min_score=0.25, progress=progress)
    for code, title, o in zip(todo[code_col].astype(str).str.strip(), todo[title_col], outs):
        cands = o.candidates
        if not cands or cands[0].score < min_score:
            best = f" Best weak candidate: {cands[0].code} ({cands[0].score:.2f})." if cands else ""
            rows.append(_row(code, title, rev, None, None, NONE_, None,
                             "No candidate reached the minimum similarity." + best, "unmapped"))
            continue
        top = cands[0]
        close = [c for c in cands if top.score - c.score <= ONE_TO_MANY_MARGIN and c.score >= min_score]
        if len(close) > 1 and not top.exact:
            for c in close:
                rows.append(_row(code, title, rev, c.code, c.title, ONE_TO_MANY, c.score,
                                 f"{len(close)} comparable candidates. {c.rationale}"))
            continue
        ntok = set(tokenize(title, language, engine.ref_lang))
        itok = set(tokenize(top.title, engine.ref_lang))
        cov = len(ntok & itok) / len(ntok) if ntok else 0.0
        if top.exact or top.confidence == "High":
            mt = ONE_TO_ONE
        elif cov < 0.6:
            mt = PARTIAL
        else:
            mt = CLOSE
        rows.append(_row(code, title, rev, top.code, top.title, mt, top.score,
                         f"{top.rationale} Term coverage of national title: {cov:.0%}."))
    out = pd.DataFrame(rows, columns=MAP_COLUMNS)
    # many-to-one: several national codes pointing to the same single proposal
    single = out[out["Mapping_Type"].isin([ONE_TO_ONE, CLOSE]) & out["Validation_Status"].eq("suggested")]
    counts = single.groupby("ISIC_Code")["National_Code"].nunique()
    for isic, n in counts[counts > 1].items():
        m = single["ISIC_Code"].eq(isic)
        idx = single.index[m]
        out.loc[idx, "Mapping_Type"] = MANY_TO_ONE
        out.loc[idx, "Mapping_Rationale"] += f" Shared with {n - 1} other national code(s)."
    return out


# ----------------------------------------------------------------- persistence
def save_mappings(df: pd.DataFrame, classification_id: int, revision: str, db_path=None) -> pd.DataFrame:
    """Replace machine proposals; keep codes that already carry an expert decision. Adds Mapping_ID."""
    decided = ("validated", "modified", "rejected")
    with session_scope(db_path) as s:
        keep = {r.national_code for r in s.query(MappingResult).filter(
            MappingResult.classification_id == classification_id, MappingResult.isic_revision == revision,
            MappingResult.validation_status.in_(decided))}
        s.query(MappingResult).filter(
            MappingResult.classification_id == classification_id, MappingResult.isic_revision == revision,
            ~MappingResult.validation_status.in_(decided)).delete(synchronize_session=False)
        new = df[~df["National_Code"].isin(keep)]
        objs = [MappingResult(classification_id=classification_id, national_code=r.National_Code,
                              national_title=r.National_Title, isic_revision=revision, isic_code=r.ISIC_Code,
                              mapping_type=r.Mapping_Type,
                              similarity_score=None if r.Similarity_Score != r.Similarity_Score else r.Similarity_Score,
                              rationale=r.Mapping_Rationale, validation_status=r.Validation_Status)
                for r in new.itertuples()]
        s.add_all(objs)
    return load_mappings(classification_id, revision, db_path)


def load_mappings(classification_id: int, revision: str, db_path=None) -> pd.DataFrame:
    from core import version_manager as vm
    cats = vm.get_categories(revision, db_path=db_path)
    titles = dict(zip(cats.code, cats.title))
    with session_scope(db_path) as s:
        rows = [(m.id, m.national_code, m.national_title, m.isic_revision, m.isic_code, titles.get(m.isic_code),
                 m.mapping_type, m.similarity_score, m.rationale, m.validation_status, m.expert_comments)
                for m in s.query(MappingResult).filter_by(classification_id=classification_id,
                                                          isic_revision=revision).order_by(MappingResult.id)]
    return pd.DataFrame(rows, columns=["Mapping_ID"] + MAP_COLUMNS)


def mapping_stats(db_path=None) -> dict:
    with session_scope(db_path) as s:
        total = s.query(NationalCategory).count()
        rows = s.query(MappingResult.classification_id, MappingResult.national_code, MappingResult.isic_code,
                       MappingResult.validation_status).all()
    mapped = {(c, n) for c, n, i, st in rows if i and st != "rejected"}
    return {"national_codes": total, "mapped": len(mapped),
            "validated": len({(c, n) for c, n, i, st in rows if st in ("validated", "modified", "official")})}
