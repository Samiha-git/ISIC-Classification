"""Module: Settings & Documentation (about + threshold calibration)."""
import streamlit as st
import config
from utils.i18n import tr


def _about():
    st.write(tr("Database: {db} · Version: {v}").format(db=f"`{config.DB_PATH}`", v=config.APP_VERSION))
    from core.semantic_engine import semantic_status
    ok, msg = semantic_status()
    st.write(tr("Semantic layer: ✅ {m}" if ok else "Semantic layer: not available — {m}").format(m=msg))
    st.markdown(tr("ABOUT_TEXT"))

def render():
    st.subheader("Settings & Documentation")
    t1, t2 = st.tabs(["About", "Calibration"])
    with t1:
        _about()
    with t2:
        from views.calibration_page import render as render_calibration
        render_calibration()
