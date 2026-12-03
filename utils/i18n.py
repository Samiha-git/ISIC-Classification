"""English/French interface switch.

Widget labels, headings, captions and messages are looked up by their English text in FR
(utils/translations_fr.py). Streamlit functions are wrapped once so views stay readable: a missing
entry falls back to English. Dynamic messages use templates: tr("... {n} ...").format(n=...).
Not translated by design: output column names (stable export schema), technical error messages
raised by the engines, chart axis labels and data (titles, notes, rationales)."""
from __future__ import annotations
import functools
import streamlit as st
from utils.translations_fr import FR

WRAPPED = ["subheader", "header", "title", "caption", "info", "warning", "success", "error", "button",
           "checkbox", "selectbox", "multiselect", "text_input", "text_area", "slider", "file_uploader",
           "metric", "tabs", "expander", "download_button", "radio", "number_input", "spinner", "markdown"]


def current_language() -> str:
    try:
        return st.session_state.get("lang", "en")
    except Exception:
        return "en"


def tr(text):
    """Translate an English UI string when French is selected (identity otherwise / if unknown)."""
    if current_language() != "fr" or not isinstance(text, str):
        return text
    return FR.get(text, text)


def _tr_args(name, a, k):
    if name == "tabs":
        if a and isinstance(a[0], (list, tuple)):
            a = ([tr(x) for x in a[0]],) + tuple(a[1:])
    elif a and isinstance(a[0], str):
        a = (tr(a[0]),) + tuple(a[1:])
    for key in ("label", "help"):
        if key in k and isinstance(k[key], str):
            k = {**k, key: tr(k[key])}
    return a, k


def install() -> None:
    """Wrap st.* and DeltaGenerator methods (columns, tabs, sidebar...) once per process."""
    if getattr(st, "_isic_i18n", False):
        return
    from streamlit.delta_generator import DeltaGenerator
    for name in WRAPPED:
        orig_cls = getattr(DeltaGenerator, name, None)
        if orig_cls is not None:
            def make_cls(n, o):
                @functools.wraps(o)
                def w(self, *a, **k):
                    a, k = _tr_args(n, a, k)
                    return o(self, *a, **k)
                return w
            setattr(DeltaGenerator, name, make_cls(name, orig_cls))
        orig_mod = getattr(st, name, None)
        if orig_mod is not None:
            def make_mod(n, o):
                @functools.wraps(o)
                def w(*a, **k):
                    a, k = _tr_args(n, a, k)
                    return o(*a, **k)
                return w
            setattr(st, name, make_mod(name, orig_mod))
    st._isic_i18n = True
