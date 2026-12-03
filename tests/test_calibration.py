"""SYNTHETIC data only. Calibration logic is tested on hand-built score tables and a toy engine."""
import numpy as np
import pandas as pd
import pytest
import core.classification_engine as ce
from core import calibration as cal
from core.classification_engine import ClassificationEngine

CATS = pd.DataFrame({
    "code": ["A", "01", "011", "0111", "0112", "0113"],
    "title": ["S", "D", "G", "Manufacture of wooden widgets", "Repair of electronic gizmos", "Retail sale of garden gadgets"],
    "level": ["section", "division", "group", "class", "class", "class"],
    "parent_code": [None, "A", "01", "011", "011", "011"], "section": ["A"] * 6})


@pytest.fixture(autouse=True)
def restore_thresholds():
    saved = ce.current_thresholds()
    yield
    ce.set_thresholds(**saved)


def table(rows):
    """rows: (top1_score, margin, correct, exact)"""
    return pd.DataFrame({
        "Description": "x", "Truth": "T", "Top1": ["T" if r[2] else "W" for r in rows],
        "Top1_Score": [r[0] for r in rows], "Top2_Score": 0.0, "Margin": [r[1] for r in rows],
        "Top1_Exact": [r[3] for r in rows], "Lexical_OK": True, "Excluded": False,
        "Truth_Rank": [1 if r[2] else np.nan for r in rows], "Truth_Score": [r[0] if r[2] else 0.0 for r in rows],
        "Confidence_Now": "x"})


def test_evaluate_detailed_excludes_invalid_truth():
    eng = ClassificationEngine(CATS, "Rev.5")
    df = pd.DataFrame({"d": ["manufacture of wooden widgets", "repair of electronic gizmos", "zzzz", "anything"],
                       "c": ["01.11", "0112", "0113", "9999"]})
    d, excluded = cal.evaluate_detailed(eng, df, "d", "c")
    assert excluded == 1 and len(d) == 3 and list(d.columns) == cal.DETAIL_COLS
    assert d.Top1[0] == "0111" and bool(d.Top1_Exact[0]) and d.Truth_Rank[0] == 1
    m = cal.metrics(d, 0.25)
    assert m["top1_accuracy"] == pytest.approx(2 / 3) and m["inconclusive_rate"] == pytest.approx(1 / 3)


def test_metrics_confidence_sweep_and_recommend():
    rows = ([(0.92, 0.4, True, False)] * 50 + [(0.92, 0.4, False, False)] * 1 +   # high zone ~98%
            [(0.60, 0.05, True, False)] * 30 + [(0.60, 0.05, False, False)] * 30 +  # mid zone 50%
            [(0.30, 0.0, False, False)] * 20)
    d = table(rows)
    assert cal.high_precision(d, 0.9, 0.3) == (51, pytest.approx(50 / 51))
    rec = cal.recommend(d, 0.95, 0.80, min_n=30)
    assert rec["high"]["precision"] >= 0.95 and rec["high"]["n"] == 51
    assert rec["medium"]["medium_score"] > 0.6  # the 0.60 zone (50%) is not good enough for 80%
    sw = cal.sweep(d)
    assert sw.answered_rate.is_monotonic_decreasing
    ct = cal.confidence_table(d, 0.9, 0.3, 0.45, 0.25).set_index("Confidence")
    assert ct.loc["High", "Records"] == 51 and ct.loc["Medium", "Top1_accuracy"] == 0.5
    assert cal.recommend(table(rows[:10]), 0.95, 0.8, 30)["high"] is None
    assert any("Only 10" in n for n in cal.recommend(table(rows[:10]))["notes"])


def test_exact_matches_count_as_high_and_errors_table():
    d = table([(1.0, 0.0, True, True)] * 40)
    assert cal.high_precision(d, 0.95, 0.3) == (40, 1.0)
    e = cal.top_errors(table([(0.9, 0.3, False, False)] * 3), 0.25)
    assert e.iloc[0].Count == 3 and e.iloc[0].Expert_code == "T"


def test_split_reproducible_and_disjoint():
    d = table([(0.5, 0.1, True, False)] * 20)
    a1, b1 = cal.split_dev_test(d, 0.5, 1)
    a2, _ = cal.split_dev_test(d, 0.5, 1)
    assert list(a1.index) == list(a2.index) and not set(a1.index) & set(b1.index) and len(a1) + len(b1) == 20


def test_thresholds_apply_and_persist(tmp_path):
    ce.set_thresholds(high_score=0.9, high_margin=0.2, medium_score=0.5)
    eng = ClassificationEngine(CATS, "Rev.5")
    assert ce._confidence(0.8, 0.5, False, 1) == "Medium"  # 0.8 < new High threshold of 0.9
    f = tmp_path / "cal.json"
    cal.save_thresholds(ce.current_thresholds(), {"file": "t.csv"}, f)
    ce.reset_thresholds()
    assert ce.HIGH_SCORE == 0.75
    import json
    ce.set_thresholds(**json.loads(f.read_text())["thresholds"])
    assert ce.HIGH_SCORE == 0.9 and eng.classify("zzzz qqqq").status == "inconclusive"
    # default min_score is resolved at call time
    ce.set_thresholds(min_score=0.99)
    assert eng.classify("manufacture of wooden widgets").candidates[0].exact  # exact still scores 1.0
    assert eng.classify("wooden widgets").status == "inconclusive"
