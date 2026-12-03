"""Code and description validation (v0.4). Independent of Streamlit.

Description checks are HEURISTICS that flag records for expert review; they never decide that a
classification is right or wrong."""
from __future__ import annotations
import re
import pandas as pd
from core.text_processor import tokenize
from utils.text_cleaner import normalize_text

LEVEL_ORDER = ["class", "group", "division", "section"]
GENERIC = {"services", "service", "activities", "activity", "business", "company", "trade", "commerce",
           "other", "others", "general", "misc", "divers", "autres", "activite", "activites",
           "entreprise", "societe", "شركه", "خدمات", "نشاط", "تجاره", "اخري"}
_SEP = re.compile(r"[;,/]| and | et | و ")
REVIEW_FLAGS = {"empty", "too_short", "generic", "multiple_activities", "inconsistent",
                "code_not_among_top_candidates"}


def clean_code(c) -> str:
    if c is None or (isinstance(c, float) and c != c):
        return ""
    return str(c).strip().replace(".", "").replace(" ", "").upper()


class CodeValidator:
    """Checks a code against a specific revision: existence, level, hierarchy, revision compatibility."""

    def __init__(self, cats: dict[str, pd.DataFrame]):
        self.idx = {r: d.drop_duplicates("code").set_index("code") for r, d in cats.items() if not d.empty}

    @classmethod
    def from_db(cls, db_path=None):
        from core import version_manager as vm
        return cls({r: vm.get_categories(r, db_path=db_path) for r in vm.installed_revisions(db_path)})

    def check(self, code, revision: str, expected_level: str | None = "class") -> list[str]:
        c = clean_code(code)
        if not c:
            return ["empty_code"]
        if revision not in self.idx:
            return [f"revision_not_installed:{revision}"]
        ix = self.idx[revision]
        if c not in ix.index:
            others = [r for r, i in self.idx.items() if r != revision and c in i.index]
            return [f"code_not_in_{revision}"] + ([f"exists_in:{','.join(others)}"] if others else [])
        row = ix.loc[c]
        cur, issues = row["level"], []
        if cur not in LEVEL_ORDER:
            return ["unknown_level"]
        if expected_level and cur != expected_level:
            issues.append(f"wrong_level:{cur}(expected {expected_level})")
        node, code_ = row, c
        for _ in range(4):
            if cur == "section":
                return issues
            parent = node["parent_code"]
            if parent is None or parent != parent or parent == "":
                issues.append("hierarchy_broken:no_parent")
                return issues
            if parent not in ix.index:
                issues.append(f"hierarchy_broken:parent_{parent}_missing")
                return issues
            if cur in ("class", "group") and code_[:-1] != parent:
                issues.append(f"parent_prefix_mismatch:{parent}")
                return issues
            nxt = ix.loc[parent]
            if nxt["level"] not in LEVEL_ORDER or LEVEL_ORDER.index(nxt["level"]) != LEVEL_ORDER.index(cur) + 1:
                issues.append(f"hierarchy_level_skip:{cur}->{nxt['level']}")
                return issues
            node, cur, code_ = nxt, nxt["level"], parent
        if cur != "section":
            issues.append("hierarchy_no_section")
        return issues


def description_flags(texts: list, language: str = "auto") -> pd.DataFrame:
    norm = [normalize_text(t) for t in texts]
    tok = [tokenize(t, language) for t in texts]
    d = pd.DataFrame({"Normalized": norm})
    d["Empty"] = [n == "" for n in norm]
    d["TooShort"] = [(not e) and len(t) < 2 for e, t in zip(d["Empty"], tok)]
    d["Generic"] = [bool(t) and all(w in GENERIC for w in t) for t in tok]
    d["MultipleActivities"] = [len([s for s in _SEP.split(str(x).lower()) if s.strip()]) >= 3 for x in texts]
    d["Ambiguous"] = d["TooShort"] | d["Generic"] | d["MultipleActivities"]
    counts = d.loc[~d["Empty"], "Normalized"].value_counts()
    d["Duplicate"] = [(not e) and counts.get(n, 0) > 1 for e, n in zip(d["Empty"], d["Normalized"])]
    return d


def validate_dataset(df: pd.DataFrame, id_col: str, desc_col: str, code_col: str | None, revision: str,
                     validator: CodeValidator, language: str = "auto", engine=None,
                     expected_level: str = "class", top_k: int = 5) -> tuple[pd.DataFrame, dict]:
    descs = df[desc_col].tolist()
    f = description_flags(descs, language)
    out = pd.DataFrame({"Business_ID": df[id_col].values, "Original_Description": descs,
                        "Normalized_Description": f["Normalized"].values})
    flags = [[] for _ in descs]
    for col, name in (("Empty", "empty"), ("TooShort", "too_short"), ("Generic", "generic"),
                      ("MultipleActivities", "multiple_activities"), ("Duplicate", "duplicate")):
        for i, v in enumerate(f[col]):
            if v:
                flags[i].append(name)
    code_issues = [[] for _ in descs]
    if code_col:
        codes = [clean_code(c) for c in df[code_col]]
        out["Code"] = codes
        for i, c in enumerate(codes):
            code_issues[i] = ["missing_code"] if not c else validator.check(c, revision, expected_level)
        tmp = pd.DataFrame({"n": f["Normalized"], "c": codes})
        tmp = tmp[(tmp.n != "") & (tmp.c != "")]
        incons = set(tmp.groupby("n")["c"].nunique().loc[lambda s: s > 1].index)
        for i, n in enumerate(f["Normalized"]):
            if n in incons:
                flags[i].append("inconsistent")
        if engine is not None:
            ok = [i for i, ci in enumerate(code_issues) if not ci]
            if ok:
                outs = engine.classify_many([descs[i] for i in ok], language if language != "auto" else "en", top_k)
                for i, o in zip(ok, outs):
                    if o.candidates and codes[i] not in {c.code for c in o.candidates}:
                        flags[i].append("code_not_among_top_candidates")
    out["Code_Issues"] = ["; ".join(x) for x in code_issues]
    out["Description_Flags"] = ["; ".join(x) for x in flags]
    real_code_issue = [bool(ci) and ci != ["missing_code"] for ci in code_issues]
    out["Needs_Expert_Review"] = [rc or bool(REVIEW_FLAGS & set(fl)) for rc, fl in zip(real_code_issue, flags)]
    n = len(out)
    summary = {
        "Total records": n,
        "Empty descriptions": int(f["Empty"].sum()),
        "Ambiguous descriptions": int(f["Ambiguous"].sum()),
        "Duplicate descriptions (records)": int(f["Duplicate"].sum()),
        "Inconsistent descriptions (records)": sum("inconsistent" in x for x in flags),
        "Missing codes": sum(ci == ["missing_code"] for ci in code_issues),
        "Invalid codes": sum(real_code_issue),
        "Valid codes": sum(1 for ci in code_issues if not ci) if code_col else None,
        "Potentially incorrect (code vs description)": sum("code_not_among_top_candidates" in x for x in flags),
        "Needs expert review": int(out["Needs_Expert_Review"].sum()),
    }
    return out, summary
