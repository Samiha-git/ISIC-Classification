# Version 0.9.7 — Data governance and reference traceability

## Changes

- Added a dedicated **Data & History Management** module.
- Added consistent SQLite backup using SQLite's online backup API and a downloadable local backup.
- Added selective processing-job deletion: the selected job and its classification result rows are deleted transactionally; validation history is retained.
- Added selective mapping cleanup for undecided proposals only. Validated, modified, rejected and official mapping decisions are protected.
- Added database inventory counts and a reference-folder diagnostic.
- Clarified that automatic reference discovery uses `data/references/` only.
- Improved automatic reference discovery to detect identical duplicate files and deterministically keep one canonical copy, preferring the shallowest path. Conflicting versions continue to be resolved by modification time.
- Extended source traceability display with stored path and import timestamp, including a visible path-availability diagnostic.
- Updated application version to 0.9.7.

## Data protection

- Existing SQLite database snapshot and reference files are retained in the distribution.
- No automatic purge of expert validation history is provided.
- Mapping cleanup does not delete expert decisions.
- A backup should be created before maintenance operations.

## Validation

- Unit tests cover transactional job deletion, preservation of expert audit history, protection of decided mapping rows, and SQLite backup integrity.
- Streamlit browser/UI interaction testing is not claimed unless separately performed.
