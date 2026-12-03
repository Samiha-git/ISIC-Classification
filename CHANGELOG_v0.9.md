# ISIC Intelligence Engine — v0.9.0 and v0.9.1

## Stabilisation and corrections

1. Navigation now uses visible Streamlit buttons and direct session-state updates; CSS overlays are no longer used as click targets.
2. Home cards use a responsive two-column layout instead of seven narrow columns.
3. Classifier cache keys include SHA-256 source signatures, category counts, and explanatory-note counts.
4. Expert modifications must target an ISIC class, not a section, division, or group.
5. Manual structure/note imports clear stale classification outputs; structure import refreshes the reference scan.
6. Calibration reset clears the persisted file and restores in-memory defaults, then reruns the app.

## Validation performed

- `python -m compileall -q .`: passed.
- `python -m pytest -q --ignore=tests/test_i18n.py`: 33 passed, 1 skipped.
- Streamlit AppTest smoke tests are included but could not run in the build environment because Streamlit was unavailable.

## Operational notes

- Install dependencies with `python -m pip install -r requirements.txt`.
- Launch with `python -m streamlit run app.py`.
- Keep the existing `data/` folder when upgrading; set `ISIC_DATA_DIR` to a persistent external data folder if desired.
- Official ISIC Rev.4 and Rev.5 datasets are not included and must be imported from the relevant official source.


## v0.9.1 — Official UNSD hierarchy import

- Official UNSD code/title column headers are recognized.
- CSV reader supports UTF-8, UTF-8-BOM, Windows-1252 and Latin-1, with delimiter detection.
- Parent links are reconstructed from the one-row-per-level hierarchy.
- Codes remain strings; leading zeroes are preserved.
- Input structure is validated before database replacement.
- The supplied UNSD Rev.5 English structure is included under `data/official_sources/` for manual import, avoiding silent replacement of existing databases.
- Verification: official source imported as 830 categories (22 sections, 87 divisions, 258 groups, 463 classes); 36 tests passed, 1 skipped in the available environment.


## 0.9.2 — Rev.4 / Rev.5 integration
- Added official UNSD ISIC Rev.4 structure and Rev.4→Rev.5 correspondence sources.
- Added `.txt` delimited structure import support.
- Fixed correspondence-column selection to prefer numeric codes over section-prefixed display codes.
- Preserved section-prefixed codes, titles, GSIM change types and change descriptions.
- Added strict code validation and full class-coverage checks for the official correspondence workbook.
- Added SQLite migration for correspondence metadata and comparison output for all hierarchy levels.
