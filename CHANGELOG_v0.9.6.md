# Version 0.9.6 — classification algorithm audit and confidence-margin correction

## Changes

- Corrected the top-1/top-2 confidence margin: it is now calculated from the full class ranking, independent of `top_k` and the minimum candidate-display score.
- Added stable sorting for reproducible tie handling.
- Added input validation for `top_k`, `chunk`, and `min_score`.
- Added regression tests for a hidden close second candidate and invalid controls.
- Added `docs/ALGORITHM_AUDIT_v0.9.6.md`, documenting the implemented scoring pipeline, notes handling, confidence logic, limitations and an expert-coded benchmark protocol.
- Updated the application version to 0.9.6.

## Validation

- Python compilation: passed.
- Unit tests (excluding `tests/test_i18n.py`, which requires Streamlit in the build environment): 44 passed, 1 skipped.
- The tests use synthetic fixtures for algorithm logic. No real-world accuracy claim is made.
- Streamlit browser/UI interaction testing was not performed.

## Important

Similarity scores are not probabilities. The default weights and thresholds remain heuristic until evaluated on a representative expert-validated dataset.
