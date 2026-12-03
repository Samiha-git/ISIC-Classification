"""Local data governance: backup, selective cleanup and source-folder diagnostics."""
from datetime import datetime
from pathlib import Path
import tempfile
import streamlit as st
import pandas as pd
import config
from core import data_management as dm
from core import version_manager as vm


def render():
    st.subheader("Data & History Management")
    st.caption("Toutes les opérations restent locales. Les décisions d'experts et leur historique ne sont pas supprimés automatiquement.")
    inv = dm.database_inventory()
    cols = st.columns(4)
    for c, key, label in zip(cols, ["classification_jobs", "classification_results", "mapping_results", "validation_history"],
                             ["Processing jobs", "Classification result rows", "Mapping rows", "Expert audit entries"]):
        c.metric(label, inv.get(key, 0))

    st.markdown("### 1. Sauvegarde de la base locale")
    if st.button("Create database backup", type="primary"):
        try:
            out = Path(tempfile.gettempdir()) / f"isic_engine_backup_{datetime.now():%Y%m%d_%H%M%S}.db"
            dm.backup_database(config.DB_PATH, out)
            st.session_state["governance_backup"] = str(out)
            st.success("Sauvegarde SQLite créée.")
        except Exception as exc:
            st.error(f"Backup failed: {exc}")
    backup = st.session_state.get("governance_backup")
    if backup and Path(backup).exists():
        with open(backup, "rb") as f:
            st.download_button("Download SQLite backup", f, file_name=Path(backup).name,
                               mime="application/vnd.sqlite3")

    st.divider()
    st.markdown("### 2. Historique des traitements")
    jobs = dm.jobs_frame()
    if jobs.empty:
        st.info("Aucun traitement enregistré.")
    else:
        st.dataframe(jobs, width="stretch", hide_index=True)
        ids = jobs.job_id.astype(int).tolist()
        jid = st.selectbox("Select a processing job", ids, format_func=lambda x: f"Job #{x}")
        st.warning("La suppression efface le traitement sélectionné et ses lignes de résultats. L'historique des validations expertes est conservé comme piste d'audit.")
        confirm = st.checkbox("I understand and want to delete this processing job", key="delete_job_confirm")
        if st.button("Delete selected job", disabled=not confirm):
            try:
                n = dm.delete_job(jid)
                st.success(f"Job #{jid} deleted ({n} result rows). Audit history preserved.")
                st.rerun()
            except Exception as exc:
                st.error(str(exc))

    st.divider()
    st.markdown("### 3. Propositions de correspondance nationale–ISIC")
    maps = dm.mapping_inventory()
    if maps.empty:
        st.info("Aucune proposition de correspondance enregistrée.")
    else:
        st.dataframe(maps, width="stretch", hide_index=True)
        opts = maps.to_dict("records")
        labels = {f"{r['classification']} · {r['version']} · {r['revision']} (ID {r['classification_id']})": r
                  for r in opts}
        selected = st.selectbox("Mapping set", list(labels))
        item = labels[selected]
        st.caption("Cette opération supprime uniquement les propositions non décidées. Les correspondances validées, modifiées, rejetées ou officielles sont préservées.")
        confirm_map = st.checkbox("Confirm deletion of undecided mapping proposals", key="delete_mapping_confirm")
        if st.button("Delete undecided proposals", disabled=not confirm_map):
            try:
                n = dm.delete_undecided_mappings(item["classification_id"], item["revision"])
                st.success(f"{n} undecided mapping rows deleted.")
                st.rerun()
            except Exception as exc:
                st.error(str(exc))

    st.divider()
    st.markdown("### 4. Diagnostic du dossier des référentiels")
    st.write(f"Dossier actif : `{config.REFERENCE_DIR}`")
    config.REFERENCE_DIR.mkdir(parents=True, exist_ok=True)
    files = [p for p in config.REFERENCE_DIR.rglob('*') if p.is_file() and p.suffix.lower() in config.ALLOWED_EXTENSIONS]
    if files:
        rows = []
        for p in files:
            rows.append({"file": str(p.relative_to(config.REFERENCE_DIR)), "size_kb": round(p.stat().st_size/1024, 1),
                         "modified": datetime.fromtimestamp(p.stat().st_mtime).strftime('%Y-%m-%d %H:%M')})
        st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True)
    else:
        st.info("Aucun fichier de référence trouvé dans le dossier actif.")
    st.caption("Le chargeur automatique utilise uniquement data/references. Les fichiers placés dans data/official_sources ne sont pas chargés automatiquement.")
    if st.button("Rescan reference folder"):
        from core.reference_loader import auto_load
        st.session_state["ref_scan"] = auto_load()
        st.success("Rescan completed. See Reference Data for the import report.")
        st.rerun()

    st.divider()
    st.markdown("### 5. Politique de conservation")
    st.info("Les journaux de validation experte sont conservés. Pour préserver la traçabilité, leur purge n'est pas proposée dans cette version. Effectue une sauvegarde avant toute opération de nettoyage.")
