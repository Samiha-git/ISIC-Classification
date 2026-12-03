"""Calibration of confidence thresholds on an EXPERT-VALIDATED test set. Independent of Streamlit.

Principle: scores are similarities, not probabilities. Calibration measures, on records whose correct
class is known, how often the top-1 proposal is right at each score level, then picks thresholds that
reach a target precision. Use a hold-out split to estimate performance on unseen records."""
from __future__ import annotations
import json
from datetime import date
import numpy as np
import pandas as pd
import core.classification_engine as ce
from core.validation_engine import clean_code

EVAL_FLOOR = 0.05  # candidates below this are not even collected for analysis
DETAIL_COLS = ["Description", "Truth", "Top1", "Top1_Score", "Top2_Score", "Margin", "Top1_Exact",
               "Lexical_OK", "Excluded", "Truth_Rank", "Truth_Score", "Confidence_Now"]


def evaluate_detailed(engine, df: pd.DataFrame, desc_col: str, code_col: str, language: str = "en",
                      top_k: int = 5) -> tuple[pd.DataFrame, int]:
    """One row per usable test record. Records whose expert code is not a class of the revision are
    excluded (their number is returned)."""
    valid = set(engine.cats["code"])
    truth = [clean_code(c) for c in df[code_col]]
    keep = [t in valid for t in truth]
    excluded = len(keep) - sum(keep)
    sub = df[keep]
    truth = [t for t, k in zip(truth, keep) if k]
    outs = engine.classify_many(sub[desc_col].tolist(), language, top_k, min_score=EVAL_FLOOR)
    rows = []
    for desc, t, o in zip(sub[desc_col], truth, outs):
        cs = o.candidates
        codes = [c.code for c in cs]
        rank = codes.index(t) + 1 if t in codes else np.nan
        top = cs[0] if cs else None
        lex = (ce.W_FUZZY * top.fuzzy + ce.W_TFIDF * top.tfidf) if top else 0.0
        rows.append({
            "Description": desc, "Truth": t, "Top1": top.code if top else None,
            "Top1_Score": top.score if top else 0.0, "Top2_Score": cs[1].score if len(cs) > 1 else 0.0,
            "Margin": (top.score - (cs[1].score if len(cs) > 1 else 0.0)) if top else 0.0,
            "Top1_Exact": bool(top.exact) if top else False,
            "Lexical_OK": bool(top and (top.exact or lex >= ce.LEXICAL_SUPPORT)),
            "Excluded": bool(top and top.exclusion_hits), "Truth_Rank": rank,
            "Truth_Score": cs[int(rank) - 1].score if rank == rank else 0.0,
            "Confidence_Now": top.confidence if top else "Inconclusive"})
    return pd.DataFrame(rows, columns=DETAIL_COLS), excluded


def split_dev_test(d: pd.DataFrame, frac: float = 0.5, seed: int = 42):
    dev = d.sample(frac=frac, random_state=seed)
    return dev, d.drop(dev.index)


def metrics(d: pd.DataFrame, min_score: float | None = None) -> dict:
    t = ce.MIN_SCORE if min_score is None else min_score
    n = len(d)
    if n == 0:
        return {"n": 0, "top1_accuracy": None, "top3_accuracy": None, "inconclusive_rate": None,
                "answered_rate": None, "precision_top1": None}
    ans = d.Top1_Score >= t
    c1 = ans & (d.Top1 == d.Truth)
    c3 = (d.Truth_Rank.fillna(99) <= 3) & (d.Truth_Score >= t)
    return {"n": n, "top1_accuracy": c1.sum() / n, "top3_accuracy": c3.sum() / n,
            "inconclusive_rate": 1 - ans.sum() / n, "answered_rate": ans.sum() / n,
            "precision_top1": (c1.sum() / ans.sum()) if ans.sum() else None}


def _high_mask(d, hs, hm):
    return (d.Top1_Exact | ((d.Top1_Score >= hs) & (d.Margin >= hm))) & d.Lexical_OK & ~d.Excluded


def high_precision(d: pd.DataFrame, hs: float, hm: float) -> tuple[int, float | None]:
    sel = _high_mask(d, hs, hm)
    n = int(sel.sum())
    return n, (float((d.Top1[sel] == d.Truth[sel]).mean()) if n else None)


def confidence_table(d: pd.DataFrame, hs, hm, ms, min_score) -> pd.DataFrame:
    """Observed top-1 accuracy per confidence level under the given thresholds."""
    conf = np.where(d.Top1_Score < min_score, "Inconclusive",
                    np.where(_high_mask(d, hs, hm), "High", np.where(d.Top1_Score >= ms, "Medium", "Low")))
    t = pd.DataFrame({"Confidence": conf, "ok": d.Top1 == d.Truth})
    g = t.groupby("Confidence")["ok"].agg(Records="size", Correct="sum").reset_index()
    g["Top1_accuracy"] = (g.Correct / g.Records).round(3)
    order = {"High": 0, "Medium": 1, "Low": 2, "Inconclusive": 3}
    return g.sort_values("Confidence", key=lambda s: s.map(order)).reset_index(drop=True)


def sweep(d: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for t in np.round(np.arange(0.25, 0.91, 0.05), 3):
        m = metrics(d, t)
        rows.append({"min_score": round(float(t), 2), **{k: (None if v is None else round(float(v), 4))
                                                        for k, v in m.items() if k != "n"}})
    return pd.DataFrame(rows)


def recommend(d: pd.DataFrame, target_high: float = 0.95, target_medium: float = 0.80, min_n: int = 30) -> dict:
    """Pick thresholds on the calibration data. High: the combination (score, margin) reaching the target
    precision with the most records. Medium: the lowest score whose top-1 precision reaches the target."""
    notes, high, medium = [], None, None
    for hs in np.round(np.arange(0.5, 0.96, 0.05), 3):
        for hm in np.round(np.arange(0.0, 0.31, 0.05), 3):
            n, p = high_precision(d, hs, hm)
            if n >= min_n and p is not None and p >= target_high and (high is None or n > high["n"]):
                high = {"high_score": round(float(hs), 2), "high_margin": round(float(hm), 2),
                        "n": n, "precision": round(p, 3)}
    if high is None:
        notes.append(f"No (score, margin) combination reaches {target_high:.0%} precision for 'High' with at "
                     f"least {min_n} records: keep the current thresholds or add test records.")
    for ms in np.round(np.arange(0.25, 0.9, 0.025), 3):  # rounded: float noise must not drop boundary records
        sel = d.Top1_Score >= ms
        n = int(sel.sum())
        if n >= min_n:
            p = float((d.Top1[sel] == d.Truth[sel]).mean())
            if p >= target_medium:
                medium = {"medium_score": round(float(ms), 3), "n": n, "precision": round(p, 3)}
                break
    if medium is None:
        notes.append(f"No score threshold reaches {target_medium:.0%} top-1 precision with at least {min_n} records.")
    if len(d) < 100:
        notes.append(f"Only {len(d)} test records: estimates are unstable. 200+ expert-coded records are advisable.")
    return {"high": high, "medium": medium, "notes": notes}


def top_errors(d: pd.DataFrame, min_score: float | None = None, top: int = 15) -> pd.DataFrame:
    t = ce.MIN_SCORE if min_score is None else min_score
    w = d[(d.Top1_Score >= t) & (d.Top1 != d.Truth)]
    return (w.groupby(["Truth", "Top1"]).size().reset_index(name="Count")
            .sort_values("Count", ascending=False).head(top).rename(columns={"Truth": "Expert_code", "Top1": "Proposed_code"}))


def save_thresholds(thresholds: dict, provenance: dict, path=None) -> None:
    path = path or ce.CALIBRATION_FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"thresholds": thresholds, "provenance": {**provenance, "saved_on": str(date.today())}},
                               indent=2, ensure_ascii=False), encoding="utf-8")


def clear_saved(path=None) -> None:
    p = path or ce.CALIBRATION_FILE
    if p.exists():
        p.unlink()
    ce.reset_thresholds()
