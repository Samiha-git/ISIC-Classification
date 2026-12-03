# ISIC Intelligence Engine — v0.9.5

## Audit findings and targeted corrections
- The uploaded source archive contained a v0.9.4 changelog claiming pagination, but the actual expert review UI still used `head(limit)` and therefore displayed only the first selected number of pending records. The application version metadata also still reported 0.9.3.
- Added real page navigation to the existing Expert review queue without introducing a new module or changing the database schema.
- Added page sizes of 100, 250, 500 and 1,000 records, previous/next navigation, direct page selection, and visible record-range indicators.
- The pending queue is filtered first and then paginated, so all records matching the confidence filter remain reachable.
- Bulk rejection now rejects every candidate alternative associated with each selected source record, rather than only the rank-1 row. The number reported is the number of source records processed.
- The review queue refreshes after decisions; already processed records leave the pending queue.
- Updated application version metadata to 0.9.5.

## Regression tests
- Added a 7,005-record pagination test covering the first, second and final pages and page clamping.
- Added a regression test verifying that bulk rejection covers all candidate alternatives for a selected source record.
- `python -m compileall -q app.py config.py core database utils views tests`: passed.
- `PYTHONPATH=. python -m pytest -q --ignore=tests/test_i18n.py`: 42 passed, 1 skipped.
- The i18n test is excluded because Streamlit is not installed in this build environment. No live browser interaction test was performed.
