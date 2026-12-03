"""Shared semantic-layer toggle."""
import streamlit as st
from utils.i18n import tr
from core.semantic_engine import semantic_status


def semantic_toggle():
    ok, msg = semantic_status()
    st.checkbox("Use the local semantic layer (multilingual matching)", key="use_sem", disabled=not ok)
    st.caption(tr("✅ {m}" if ok else "ℹ️ Semantic layer unavailable: {m}").format(m=msg))
    return ok and st.session_state.get("use_sem", False)
