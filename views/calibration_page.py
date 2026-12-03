"""Streamlit view: threshold calibration on an expert-validated test set (logic in core/calibration.py)."""
import pandas as pd
import plotly.express as px
import streamlit as st
from utils.i18n import tr
import config
import core.classification_engine as ce
from core import calibration as cal
from core import version_manager as vm
from core.classification_engine import ClassificationEngine
from core.semantic_engine import semantic_status
from utils.export_manager import to_excel_multi
from utils.file_handler import read_dataset

LANGS = {"English": "en", "Français": "fr", "العربية": "ar"}
pct = lambda v: "—" if v is None else f"{100 * v:.1f}%"


def render():
    st.markdown("Calibrate the confidence thresholds on records **already coded by experts**. "
                "Scores are similarities, not probabilities: this measures how often a proposal is right at each score level.")
    t = ce.current_thresholds()
    st.caption(tr("Active thresholds: {t}  ·  {state}").format(
        t=t, state=tr("calibrated file in use" if ce.CALIBRATION_FILE.exists() else "defaults")))
    up = st.file_uploader("Expert-validated test set (Excel / CSV)", type=["csv", "xlsx", "xls"], key="cal_up")
    if up:
        try:
            df = read_dataset(up)
        except Exception as e:
            st.error(str(e))
            return
        c = st.columns(4)
        dc = c[0].selectbox("Description column", df.columns, key="cal_d")
        cc = c[1].selectbox("Expert ISIC code column", df.columns, index=min(1, len(df.columns) - 1), key="cal_c")
        rev = c[2].selectbox("ISIC revision", config.SUPPORTED_REVISIONS, key="cal_r")
        lang = c[3].selectbox("Language", list(LANGS), key="cal_l")
        sem_ok, _ = semantic_status()
        variants = ["Lexical + notes", "Lexical, notes ignored"] + (["Lexical + notes + semantic"] if sem_ok else [])
        chosen = st.multiselect("Configurations to compare (the first one is calibrated)", variants, variants[:1])
        c = st.columns(3)
        hold = c[0].checkbox("Hold-out: calibrate on a random half, report on the other", True)
        th = c[1].slider("Target precision for 'High'", 0.80, 0.99, 0.95, 0.01)
        tm = c[2].slider("Target precision for 'Medium'", 0.50, 0.95, 0.80, 0.05)
        if st.button("Run calibration", type="primary") and chosen:
            if rev not in vm.installed_revisions():
                st.warning(tr("ISIC {rev} reference data is not installed.").format(rev=rev))
                return
            comp, first = [], None
            with st.spinner("Evaluating…"):
                for name in chosen:
                    eng = ClassificationEngine.from_db(rev, semantic="auto" if "semantic" in name else "off",
                                                       use_notes="ignored" not in name)
                    d, excl = cal.evaluate_detailed(eng, df, dc, cc, LANGS[lang])
                    comp.append({"Configuration": name, **{k: (round(v, 3) if isinstance(v, float) else v)
                                                           for k, v in cal.metrics(d).items()}})
                    first = first or (name, d, excl)
            name, d, excl = first
            dev, test = cal.split_dev_test(d) if hold else (d, None)
            st.session_state["cal"] = {"name": name, "d": d, "dev": dev, "test": test, "excl": excl, "comp": pd.DataFrame(comp),
                                       "rec": cal.recommend(dev, th, tm), "file": up.name, "rev": rev, "hold": hold}
    r = st.session_state.get("cal")
    if not r:
        return
    st.success(tr("{n} usable records · {x} excluded (expert code is not a class of {rev})").format(
        n=len(r["d"]), x=r["excl"], rev=r["rev"]))
    st.markdown("**Comparison of configurations (current thresholds, all usable records)**")
    st.dataframe(r["comp"], width="stretch", hide_index=True)
    dev, test, rec = r["dev"], r["test"], r["rec"]
    m = cal.metrics(dev)
    cols = st.columns(4)
    cols[0].metric("Top-1 accuracy", pct(m["top1_accuracy"]))
    cols[1].metric("Top-3 accuracy", pct(m["top3_accuracy"]))
    cols[2].metric("Inconclusive", pct(m["inconclusive_rate"]))
    cols[3].metric("Precision when answered", pct(m["precision_top1"]))
    st.markdown("**Observed accuracy per confidence level (current thresholds)**")
    st.dataframe(cal.confidence_table(dev, t["high_score"], t["high_margin"], t["medium_score"], t["min_score"]),
                 width="stretch", hide_index=True)
    sw = cal.sweep(dev)
    long = sw.melt("min_score", ["answered_rate", "precision_top1"], "Measure", "Value")
    st.markdown("**Coverage vs precision by minimum score**")
    st.plotly_chart(px.line(long, x="min_score", y="Value", color="Measure",
                            color_discrete_sequence=[config.COLORS["blue"], config.COLORS["turquoise"]]), width="stretch")
    st.markdown("**Recommendation**")
    new = dict(t)
    if rec["high"]:
        new.update(high_score=rec["high"]["high_score"], high_margin=rec["high"]["high_margin"])
        st.write(tr("High: score ≥ {hs} and margin ≥ {hm} → {n} records, precision {p}").format(
            hs=rec["high"]["high_score"], hm=rec["high"]["high_margin"], n=rec["high"]["n"], p=pct(rec["high"]["precision"])))
    if rec["medium"]:
        new["medium_score"] = rec["medium"]["medium_score"]
        st.write(tr("Medium: score ≥ {ms} → {n} records, precision {p}").format(
            ms=rec["medium"]["medium_score"], n=rec["medium"]["n"], p=pct(rec["medium"]["precision"])))
    for n in rec["notes"]:
        st.warning(n)
    if test is not None and len(test):
        n0, p0 = cal.high_precision(test, t["high_score"], t["high_margin"])
        n1, p1 = cal.high_precision(test, new["high_score"], new["high_margin"])
        st.info(tr("Unseen hold-out ({n} records) — 'High' now: {n0} records, precision {p0} · with recommended thresholds: {n1} records, precision {p1}.").format(
            n=len(test), n0=n0, p0=pct(p0), n1=n1, p1=pct(p1)))
    new["min_score"] = st.number_input("Minimum score (below = inconclusive)", 0.05, 0.9, float(t["min_score"]), 0.05)
    b = st.columns(2)
    if b[0].button("Apply and save thresholds", type="primary"):
        ce.set_thresholds(**new)
        cal.save_thresholds(new, {"file": r["file"], "n_records": len(r["d"]), "holdout": r["hold"],
                                  "configuration": r["name"], "revision": r["rev"]})
        st.success("Thresholds applied and saved (data/calibration.json). Reload the classification page to use them.")
    if b[1].button("Reset to defaults"):
        cal.clear_saved()
        st.session_state.pop("cal", None)
        st.success("Defaults restored.")
        st.rerun()
    st.download_button("Download calibration report (Excel)", to_excel_multi({
        "Comparison": r["comp"], "Sweep": sw, "Confidence": cal.confidence_table(dev, **{
            "hs": t["high_score"], "hm": t["high_margin"], "ms": t["medium_score"], "min_score": t["min_score"]}),
        "Top_errors": cal.top_errors(dev), "Detail": r["d"]}), "calibration_report.xlsx")
    st.markdown("**Most frequent confusions**")
    st.dataframe(cal.top_errors(dev), width="stretch", hide_index=True)
