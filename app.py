"""ISIC Intelligence Engine — Streamlit app: home page, horizontal module bar (see views/_shell.py)."""
import streamlit as st
import config
from utils.i18n import install

install()
from database.database import init_db  # noqa: E402

st.set_page_config(page_title=config.APP_NAME, page_icon="🧭", layout="wide", initial_sidebar_state="collapsed")
from security.prepare_runtime import prepare_runtime  # noqa: E402
from security.auth import require_login  # noqa: E402

prepare_runtime()
if not require_login():
    st.stop()
init_db()
if "ref_scan" not in st.session_state:  # read data/references/ once per session (new or changed files only)
    from core.reference_loader import auto_load
    with st.spinner("Loading reference files…"):
        st.session_state["ref_scan"] = auto_load()

from views import _shell  # noqa: E402

_shell.run()
