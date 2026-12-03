"""Hybrid classification engine: exact + fuzzy + TF-IDF (+ optional local semantic layer),
with rule hints from explanatory notes (inclusions / exclusions).

Independent of Streamlit. Suggestions are machine-generated and never official until an expert
validates them. Thresholds are heuristic and NOT calibrated probabilities."""
from __future__ import annotations
import re
from dataclasses import dataclass, field
import numpy as np
import pandas as pd
import config
from core.similarity_engine import SimilarityEngine
from core.text_processor import prepare, tokenize
from utils.text_cleaner import normalize_text

W_FUZZY, W_TFIDF = 0.4, 0.6
HIGH_SCORE, HIGH_MARGIN, MEDIUM_SCORE, MIN_SCORE = 0.75, 0.15, 0.45, 0.25
SEMANTIC_FLOOR = 0.35   # cosine below this is treated as no semantic evidence (to calibrate)
LEXICAL_SUPPORT = 0.30  # High confidence requires lexical evidence (or an exact match)
RULE_OVERLAP = 0.8      # share of a note item's terms that must appear in the description


@dataclass
class Candidate:
    rank: int
    code: str
    title: str
    level: str
    section: str | None
    division: str
    group: str
    score: float
    fuzzy: float
    tfidf: float
    exact: bool
    confidence: str
    rationale: str
    notes: dict = field(default_factory=dict)
    semantic: float | None = None
    exclusion_hits: list = field(default_factory=list)  # [(note text, [redirect codes])]
    inclusion_hits: list = field(default_factory=list)


@dataclass
class Outcome:
    original: str
    normalized: str
    status: str  # candidates | inconclusive | empty
    candidates: list[Candidate] = field(default_factory=list)
    message: str = ""


def _confidence(score: float, margin: float, exact: bool, rank: int,
                lexical_ok: bool = True, excluded: bool = False) -> str:
    if rank == 1 and lexical_ok and not excluded and (exact or (score >= HIGH_SCORE and margin >= HIGH_MARGIN)):
        return "High"
    return "Medium" if score >= MEDIUM_SCORE else "Low"


def _items(notes: dict, kind: str) -> list[str]:
    out = []
    for t in notes.get(kind, []):
        for part in re.split(r"[;\n]", t):
            part = part.strip(" -•*\t")
            if part:
                out.append(part)
    return out


class ClassificationEngine:
    def __init__(self, categories: pd.DataFrame, revision: str, reference_language: str = "en",
                 notes: dict | None = None, semantic_encoder=None, model_name: str = "",
                 use_notes: bool = True, cache_dir=None):
        cats = categories[categories["level"] == "class"]
        if cats.empty:
            cats = categories[categories["level"] != "section"]
        if cats.empty:
            raise ValueError("No classifiable categories: install the ISIC reference data first.")
        self.revision, self.ref_lang = revision, reference_language
        self.cats = cats.reset_index(drop=True)
        self.notes = notes or {}
        self.prepared_titles = [prepare(t, reference_language) for t in self.cats["title"]]
        docs = []
        for code, title in zip(self.cats["code"], self.cats["title"]):
            inc = " ".join(_items(self.notes.get(code, {}), "includes")) if use_notes else ""
            docs.append(prepare(f"{title} {title} {inc}", reference_language) if inc else prepare(title, reference_language))
        self.sim = SimilarityEngine(self.prepared_titles, docs)
        self.excl, self.incl = {}, {}
        if use_notes:
            for code, nd in self.notes.items():
                for kind, store in (("excludes", self.excl), ("includes", self.incl)):
                    its = []
                    for item in _items(nd, kind):
                        toks = frozenset(tokenize(re.sub(r"\(.*?\)|\d+", " ", item), reference_language))
                        if len(toks) >= 2:
                            its.append((item, toks, re.findall(r"\b\d{3,4}\b", item)))
                    if its:
                        store[code] = its
        self.semantic = None
        if semantic_encoder is not None:
            from core.semantic_engine import SemanticEngine
            self.semantic = SemanticEngine(semantic_encoder, list(self.cats["title"]), cache_dir, model_name)

    @property
    def semantic_enabled(self) -> bool:
        return self.semantic is not None

    @classmethod
    def from_db(cls, revision: str, reference_language: str = "en", db_path=None, semantic: str = "off",
                use_notes: bool = True):
        """semantic: 'off' (default) or 'auto' (use the local model if installed, else silently lexical only)."""
        from core import version_manager as vm
        from core.semantic_engine import load_encoder, semantic_status
        from database.database import session_scope
        from database.models import ClassificationNote, IsicCategory
        cats = vm.get_categories(revision, db_path=db_path)
        notes: dict = {}
        with session_scope(db_path) as s:
            q = (s.query(IsicCategory.code, ClassificationNote.note_type, ClassificationNote.text)
                 .join(ClassificationNote, ClassificationNote.category_id == IsicCategory.id)
                 .filter(IsicCategory.revision == revision))
            for code, t, txt in q:
                notes.setdefault(code, {}).setdefault(t, []).append(txt)
        enc, name = None, ""
        if semantic == "auto":
            ok, _ = semantic_status()
            if ok:
                enc, name = load_encoder(str(config.SEMANTIC_MODEL_DIR)), config.SEMANTIC_MODEL_DIR.name
        return cls(cats, revision, reference_language, notes, enc, name, use_notes=use_notes,
                   cache_dir=config.DATA_DIR / "processed")

    # ------------------------------------------------------------------
    def classify(self, text: str, language: str = "en", top_k: int = 3, min_score: float | None = None) -> Outcome:
        return self.classify_many([text], language, top_k, min_score)[0]

    def classify_many(self, texts, language: str = "en", top_k: int = 3,
                      min_score: float | None = None, chunk: int = 500, progress=None) -> list[Outcome]:
        """Classify descriptions in batches.

        The confidence margin is always computed against the true second-ranked
        class, independently of `top_k` and `min_score`. These display controls
        must never make a proposal look more certain by hiding alternatives.
        """
        min_score = MIN_SCORE if min_score is None else float(min_score)
        if isinstance(top_k, bool) or int(top_k) != top_k or top_k < 1:
            raise ValueError("top_k must be a positive integer.")
        if isinstance(chunk, bool) or int(chunk) != chunk or chunk < 1:
            raise ValueError("chunk must be a positive integer.")
        if not 0.0 <= min_score <= 1.0:
            raise ValueError("min_score must be between 0 and 1.")
        top_k, chunk = int(top_k), int(chunk)
        langs = (language, self.ref_lang)
        prepared = [prepare(t, *langs) for t in texts]
        orig_of: dict[str, str] = {}
        for p, t in zip(prepared, texts):
            if p:
                orig_of.setdefault(p, str(t).strip())
        uniq = list(orig_of)
        cache: dict[str, list[Candidate]] = {}
        for i in range(0, len(uniq), chunk):
            part = uniq[i:i + chunk]
            fz, tf = self.sim.fuzzy_matrix(part), self.sim.tfidf_matrix(part)
            lex = W_FUZZY * fz + W_TFIDF * tf
            sem = None
            if self.semantic:
                sem = self.semantic.scores([orig_of[q] for q in part])
                sem = np.where(sem >= SEMANTIC_FLOOR, sem, 0.0).astype(np.float32)
            comb = np.maximum(lex, sem) if sem is not None else lex
            for j, q in enumerate(part):
                ex = self.sim.exact(q)
                row = comb[j].copy()
                for k in ex:
                    row[k] = 1.0
                cache[q] = self._candidates(q, row, lex[j], fz[j], tf[j], None if sem is None else sem[j],
                                            set(ex), top_k, min_score)
            if progress:
                progress(min(1.0, (i + chunk) / max(1, len(uniq))))
        out = []
        for orig, p in zip(texts, prepared):
            norm = normalize_text(orig)
            if not p:
                out.append(Outcome(str(orig or ""), norm, "empty", [], "Empty or uninformative description."))
            elif not cache[p]:
                out.append(Outcome(str(orig), norm, "inconclusive", [],
                                   "No candidate reached the minimum similarity: insufficient information "
                                   "or language not covered by the installed reference titles."))
            else:
                out.append(Outcome(str(orig), norm, "candidates", cache[p]))
        return out

    def _hits(self, store, code, qtok):
        return [(item, codes) for item, toks, codes in store.get(code, [])
                if len(toks & qtok) / len(toks) >= RULE_OVERLAP]

    def _candidates(self, q, row, lex, fz, tf, sem, exact_set, top_k, min_score) -> list[Candidate]:
        # Stable sorting makes tied scores reproducible. Keep the full ranking
        # for the confidence margin; only the returned candidate list is cut.
        full_order = np.argsort(-row, kind="stable")
        order = [i for i in full_order[:top_k] if row[i] >= min_score]
        qtok, res = set(q.split()), []
        for r, i in enumerate(order, 1):
            c = self.cats.iloc[i]
            code, score = str(c["code"]), float(row[i])
            nxt = float(row[full_order[r]]) if r < len(full_order) else 0.0
            exact = i in exact_set
            lexical_ok = exact or float(lex[i]) >= LEXICAL_SUPPORT
            ex_hits, in_hits = self._hits(self.excl, code, qtok), self._hits(self.incl, code, qtok)
            if exact:
                why = "Exact match with the normalized official title."
            else:
                shared = sorted(qtok & set(self.prepared_titles[i].split()))
                why = f"Fuzzy {fz[i]:.2f}, TF-IDF {tf[i]:.2f}"
                if sem is not None:
                    why += f", semantic {sem[i]:.2f}"
                why += f"; shared terms: {', '.join(shared)}." if shared else "; no shared whole terms."
                if not lexical_ok and sem is not None and sem[i] > 0:
                    why += " Semantic similarity only (no strong lexical evidence): confidence capped at Medium."
            if in_hits:
                why += f" Matches an inclusion note: “{in_hits[0][0][:90]}”."
            if ex_hits:
                redirect = sorted({x for _, cs in ex_hits for x in cs})
                why += (f" Possible EXCLUSION per official notes: “{ex_hits[0][0][:90]}”"
                        + (f" (see {', '.join(redirect)})." if redirect else ".") + " Review before accepting.")
            if r == 1 and len(full_order) > 1 and score - nxt < HIGH_MARGIN:
                why += " Close alternatives exist: review all candidates."
            res.append(Candidate(
                rank=r, code=code, title=c["title"], level=c["level"], section=c.get("section"),
                division=code[:2], group=code[:3], score=round(score, 4), fuzzy=round(float(fz[i]), 4),
                tfidf=round(float(tf[i]), 4), exact=exact,
                confidence=_confidence(score, score - nxt, exact, r, lexical_ok, bool(ex_hits)),
                rationale=why, notes=self.notes.get(code, {}),
                semantic=None if sem is None else round(float(sem[i]), 4),
                exclusion_hits=ex_hits, inclusion_hits=in_hits))
        return res


OUTPUT_COLUMNS = ["Business_ID", "Original_Activity_Description", "Normalized_Description",
                  "ISIC_Version", "Proposed_ISIC_Code", "ISIC_Class_Title", "Candidate_Rank",
                  "Similarity_Score", "Confidence_Level", "Classification_Rationale",
                  "Validation_Status", "Validated_ISIC_Code"]


def classify_dataframe(engine: ClassificationEngine, df: pd.DataFrame, id_col: str, desc_col: str,
                       language: str = "en", top_k: int = 3, min_score: float | None = None,
                       progress=None) -> pd.DataFrame:
    outcomes = engine.classify_many(df[desc_col].tolist(), language, top_k, min_score, progress=progress)
    rows = []
    for bid, o in zip(df[id_col].tolist(), outcomes):
        base = {"Business_ID": bid, "Original_Activity_Description": o.original,
                "Normalized_Description": o.normalized, "ISIC_Version": engine.revision}
        if o.status != "candidates":
            rows.append({**base, "Proposed_ISIC_Code": None, "ISIC_Class_Title": None, "Candidate_Rank": None,
                         "Similarity_Score": None, "Confidence_Level": "Inconclusive",
                         "Classification_Rationale": o.message, "Validation_Status": "unclassified",
                         "Validated_ISIC_Code": None})
        for c in o.candidates:
            rows.append({**base, "Proposed_ISIC_Code": c.code, "ISIC_Class_Title": c.title,
                         "Candidate_Rank": c.rank, "Similarity_Score": c.score,
                         "Confidence_Level": c.confidence, "Classification_Rationale": c.rationale,
                         "Validation_Status": "suggested", "Validated_ISIC_Code": None})
    return pd.DataFrame(rows, columns=OUTPUT_COLUMNS)


def evaluate(engine: ClassificationEngine, test_df: pd.DataFrame, desc_col: str, code_col: str,
             language: str = "en") -> dict:
    """Top-1 / Top-3 accuracy and inconclusive rate on an EXPERT-VALIDATED test set."""
    outs = engine.classify_many(test_df[desc_col].tolist(), language, top_k=3)
    truth = test_df[code_col].astype(str).tolist()
    n = len(truth)
    t1 = sum(1 for o, t in zip(outs, truth) if o.candidates and o.candidates[0].code == t)
    t3 = sum(1 for o, t in zip(outs, truth) if any(c.code == t for c in o.candidates))
    inc = sum(1 for o in outs if o.status != "candidates")
    return {"n": n, "top1": t1 / n if n else 0.0, "top3": t3 / n if n else 0.0,
            "inconclusive_rate": inc / n if n else 0.0}


# ---- thresholds: defaults, runtime override, persisted calibration (data/calibration.json) ----
DEFAULT_THRESHOLDS = {"high_score": HIGH_SCORE, "high_margin": HIGH_MARGIN,
                      "medium_score": MEDIUM_SCORE, "min_score": MIN_SCORE}
CALIBRATION_FILE = config.DATA_DIR / "calibration.json"


def set_thresholds(high_score=None, high_margin=None, medium_score=None, min_score=None) -> None:
    g = globals()
    for name, v in (("HIGH_SCORE", high_score), ("HIGH_MARGIN", high_margin),
                    ("MEDIUM_SCORE", medium_score), ("MIN_SCORE", min_score)):
        if v is not None:
            g[name] = float(v)


def current_thresholds() -> dict:
    return {"high_score": HIGH_SCORE, "high_margin": HIGH_MARGIN, "medium_score": MEDIUM_SCORE, "min_score": MIN_SCORE}


def reset_thresholds() -> None:
    set_thresholds(**DEFAULT_THRESHOLDS)


def _load_saved_thresholds() -> None:
    try:
        import json
        if CALIBRATION_FILE.exists():
            set_thresholds(**json.loads(CALIBRATION_FILE.read_text(encoding="utf-8"))["thresholds"])
    except Exception:
        pass  # a corrupt calibration file must never prevent the engine from loading


_load_saved_thresholds()
