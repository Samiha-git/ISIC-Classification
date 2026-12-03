"""App shell: top bar (language), home page with module cards, horizontal module bar."""
import pandas as pd
import streamlit as st
import config
from core import version_manager as vm
from utils.i18n import tr
from views._theme import css, kpi

MODULES = [
    dict(id="refs", icon="📚", title="Reference Data", desc="Install ISIC Rev.4 / Rev.5, explanatory notes and the correspondence table."),
    dict(id="classify", icon="🔎", title="ISIC Classification", desc="Suggest ISIC codes for one activity or a whole file."),
    dict(id="mapping", icon="🔗", title="National–ISIC Mapping", desc="Link a national classification to ISIC."),
    dict(id="validate", icon="✅", title="Classification Validation", desc="Review, accept or correct the proposals."),
    dict(id="compare", icon="🔀", title="ISIC Rev.4 vs Rev.5", desc="See what changed between the two revisions."),
    dict(id="quality", icon="📊", title="Data Quality & Reports", desc="Quality indicators and Excel reports."),
    dict(id="settings", icon="⚙️", title="Settings & Documentation", desc="Calibrate thresholds, semantic layer, about."),
    dict(id="governance", icon="🗄️", title="Data & History Management", desc="Back up the local database and manage processing history safely."),
]


def _open(mid):
    st.session_state["module"] = mid


def _render(mid):
    if mid == "refs":
        from views.reference_page import render
    elif mid == "classify":
        from views.classification_page import render
    elif mid == "mapping":
        from views.mapping_page import render
    elif mid == "validate":
        from views.quality_page import render_validation as render
    elif mid == "compare":
        from views.version_page import render
    elif mid == "quality":
        from views.quality_page import render_quality as render
    elif mid == "governance":
        from views.governance_page import render
    else:
        from views.settings_page import render
    render()


def _topbar():
    with st.container(key="topbar"):
        c1, c2, c3 = st.columns([5, 3, 2], vertical_alignment="center")
        c1.markdown(f"<div class='brand'><div class='logo'>🧭</div><div><b>{config.APP_NAME}</b>"
                    f"<small>{tr(config.APP_SUBTITLE)}</small></div></div>", unsafe_allow_html=True)
        mode = "Hosted pilot" if config.IS_HOSTED else "Local mode · offline"
        c2.markdown(f"<span class='chip'>🟢 {tr(mode)}</span>"
                    f"<span class='chip ver'>v{config.APP_VERSION}</span>", unsafe_allow_html=True)
        c3.radio("Language / Langue", ["EN", "FR"], horizontal=True, key="lang_choice", label_visibility="collapsed")


def _status(mid, inst, stats, ms):
    import core.classification_engine as ce
    ready = bool(inst)
    if mid == "refs":
        return (" · ".join(f"{r} ✓" for r in sorted(inst, reverse=True)), "ok") if inst else ("⚠ " + tr("Not installed"), "warn")
    if mid in ("classify", "mapping"):
        if not ready:
            return tr("Needs reference data"), "warn"
        return (tr("{n} national codes").format(n=ms["national_codes"]), "ok") if mid == "mapping" and ms["national_codes"] else (tr("Ready"), "ok")
    if mid == "validate":
        if not stats["processed"]:
            return "—", "idle"
        return (tr("{n} pending").format(n=stats["pending"]), "warn") if stats["pending"] else (tr("Nothing pending"), "ok")
    if mid == "compare":
        return (tr("Ready"), "ok") if {"Rev.4", "Rev.5"} <= set(inst) else (tr("Needs Rev.4 and Rev.5"), "warn")
    if mid == "quality":
        return (tr("{n} records").format(n=stats["processed"]), "ok") if stats["processed"] else ("—", "idle")
    return (tr("Calibrated"), "ok") if ce.CALIBRATION_FILE.exists() else (tr("Default thresholds"), "idle")


def _home():
    from core.mapping_engine import mapping_stats
    from utils.audit_logger import dashboard_stats
    inst, stats, ms = vm.installed_revisions(), dashboard_stats(), mapping_stats()
    st.markdown(f"""<div class='hero'><h1>ISIC INTELLIGENCE ENGINE</h1>
<p>{tr('Turning economic activity data into structured, harmonized and reliable statistical information.')}</p>
<div class='pills'><span>🔒 {tr('Private deployment' if config.IS_HOSTED else 'Local-first · no external AI service')}</span><span>🌍 English · Français · العربية</span>
<span>🧾 {tr('Every decision traced')}</span><span>🧑‍⚖️ {tr('Suggestions validated by experts')}</span></div></div>""",
                unsafe_allow_html=True)
    st.markdown(f"<div class='sec'><h2>{tr('Modules')}</h2><span>{tr('Follow the numbered steps: load the reference data once, then classify, validate and report.')}</span></div>",
                unsafe_allow_html=True)
    # Two-column layout keeps every navigation target large enough on desktop and mobile.
    for start in range(0, len(MODULES), 2):
        cols = st.columns(2, gap="medium")
        for offset, m in enumerate(MODULES[start:start + 2]):
            n = start + offset + 1
            col = cols[offset]
            txt, kind = _status(m["id"], inst, stats, ms)
            with col.container(key=f"card_{m['id']}"):
                st.markdown(f"<div class='mcard'><div class='mstep'>{tr('Step {n}').format(n=n)}</div>"
                            f"<div class='micon'>{m['icon']}</div><div class='mtitle'>{tr(m['title'])}</div>"
                            f"<div class='mdesc'>{tr(m['desc'])}</div><span class='mstat {kind}'>{txt}</span></div>",
                            unsafe_allow_html=True)
                if st.button(tr("Open module"), key=f"open_{m['id']}", help=tr(m["title"]), width="stretch"):
                    st.session_state["module"] = m["id"]
                    st.rerun()
    _overview(inst, stats, ms)


def _overview(inst, stats, ms):
    from core import quality
    from database.database import session_scope
    from database.models import ClassificationJob
    from views.quality_page import status_chart
    st.markdown(f"<div class='sec'><h2>{tr('Overview')}</h2></div>", unsafe_allow_html=True)
    n = stats["processed"]
    c = st.columns(4)
    kpi(c[0], len(inst), "Reference classifications installed")
    kpi(c[1], n if n else "—", "Businesses processed")
    kpi(c[2], f"{100 * stats['classified'] / n:.0f}%" if n else "—", "Classification coverage (machine proposals)")
    kpi(c[3], stats["pending"] if n else "—", "Pending expert validations")
    if not inst:
        st.info("No ISIC reference data installed yet. Put the official files in the reference folder or import them in **Reference Data**.")
    cov = (tr("{mapped} of {total} national codes have a proposal ({pct}%), {validated} validated or official.").format(
        mapped=ms["mapped"], total=ms["national_codes"], pct=f"{100 * ms['mapped'] / ms['national_codes']:.0f}",
        validated=ms["validated"]) if ms["national_codes"] else tr("no national classification imported yet."))
    st.markdown(tr("**National-to-ISIC mapping coverage:** {cov}").format(cov=cov))
    rec = quality.records(quality.results_frame())
    if len(rec):
        st.markdown("**Classification status**")
        st.plotly_chart(status_chart(rec), width="stretch")
    st.subheader("Recent processing history")
    with session_scope() as s:
        jobs = s.query(ClassificationJob).order_by(ClassificationJob.id.desc()).limit(10).all()
        rows = [(j.created_at.strftime("%Y-%m-%d %H:%M"), j.job_type, j.isic_revision, j.n_records, j.status) for j in jobs]
    if rows:
        st.dataframe(pd.DataFrame(rows, columns=["When", "Type", "Revision", "Records", "Status"]), width="stretch")
    else:
        st.markdown(f"<p class='empty'>{tr('No processing yet. Figures will appear once datasets are processed.')}</p>", unsafe_allow_html=True)


def _module(mid):
    # Keep navigation controls as ordinary, visible Streamlit buttons. Avoid CSS overlays
    # and tiny seven-column targets: both are fragile across Streamlit versions/screens.
    if st.button("🏠  Home", key="home", help="Home", type="secondary"):
        st.session_state["module"] = None
        st.rerun()
    st.markdown(f"<div class='crumb'>{tr('Home')} › <b>{tr(next(m['title'] for m in MODULES if m['id'] == mid))}</b></div>", unsafe_allow_html=True)
    nav_cols = st.columns(3, gap="small")
    for i, m in enumerate(MODULES):
        with nav_cols[i % 3]:
            if st.button(f"{m['icon']} {tr(m['title'])}", key=f"go_{m['id']}",
                         type="primary" if m['id'] == mid else "secondary", width="stretch"):
                st.session_state["module"] = m["id"]
                st.rerun()
    with st.container(key=f"stage_{mid}"):
        _render(mid)


def run():
    st.session_state["lang"] = "fr" if st.session_state.get("lang_choice") == "FR" else "en"
    st.markdown(css(), unsafe_allow_html=True)
    _topbar()
    mid = st.session_state.get("module")
    _home() if mid is None else _module(mid)
