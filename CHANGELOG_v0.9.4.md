# ISIC Intelligence Engine — v0.9.4

## Expert review queue: pagination for large files
- Added page navigation to the expert review queue. Pending proposals can now be reviewed across the complete dataset instead of being limited to the first 1,000 rows.
- Added selectable page sizes (100, 250, 500 or 1,000 records), page-range indicators and per-page selection.
- Accept/reject actions refresh the queue immediately; processed records leave the pending queue while the remaining records stay accessible.
- Bulk rejection now rejects all candidate alternatives belonging to each selected source record, preventing records with multiple candidates from remaining pending after rejection.

## Validation
- Added regression coverage for bulk rejection of multi-candidate records.
- `python -m compileall -q app.py config.py core database utils views tests`: passed.
- `PYTHONPATH=. python -m pytest -q --ignore=tests/test_i18n.py`: 41 passed, 1 skipped. The i18n test was excluded because Streamlit is not installed in the build environment; a live Streamlit browser test was not run.
