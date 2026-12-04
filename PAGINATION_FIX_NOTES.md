# ISIC Intelligence Engine v0.9.8 – Pagination fix

## Changes

- Added 100/250/500/1,000-row pagination to the **Validate a dataset** results table in Classification Validation.
- Kept the complete validation result in session state; pagination only changes the visible slice.
- Kept CSV and Excel exports based on the full validation result, not the currently visible page.
- Fixed the Expert review queue navigation by removing the keyed page selectbox that could restore a stale page value after a rerun.
- Previous/Next now update the corresponding Streamlit session-state page index and rerun.
- Page indices are clamped when the filtered record count or page size changes.

## Checks performed

- Python syntax/AST parsing for project Python files: passed.
- Pagination boundary check for 4,500 rows at 1,000 rows/page: passed (5 pages; final page contains 500 rows).
- Full pytest collection could not complete in the audit runtime because Streamlit is not installed (`ModuleNotFoundError: streamlit`). The Streamlit UI must still be smoke-tested in the project's Windows virtual environment and after deployment.

## Files changed

- `views/quality_page.py`
