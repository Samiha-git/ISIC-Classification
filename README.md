# ISIC Intelligence Engine — v0.9.8
Streamlit application for local use and controlled hosted pilots. Hosted deployments require login and should use persistent storage.

## Install & run
    pip install -r requirements.txt
    streamlit run app.py
    pytest

## Reference data
The package includes the exact official UNSD ISIC Rev.5 English structure file supplied for v0.9.1 in
`data/official_sources/ISIC_Rev5_structure.csv`. Select this file in **Reference Data → Import** when you
want to install it. It is intentionally kept outside the auto-load folder so an upgrade cannot silently
replace an existing reference database.

The importer accepts both:
- Official UNSD hierarchy exports, with one row per level and headers such as `ISIC Rev 5 Code` / `ISIC Rev 5 Title`.
- Normalized CSV/Excel tables with `code`, `title` and optional `parent_code`, `level`.

CSV encodings UTF-8, UTF-8-BOM, Windows-1252 and Latin-1 are supported, with delimiter detection.
Codes are retained as text, and the hierarchy Section → Division → Group → Class is reconstructed.
Additional Rev.4 / Rev.5 files can be added to `data/references/` or imported from **Reference Data → Import**.
Source file, URL, date, version label and SHA-256 are recorded in `reference_sources`.
The tests also use small SYNTHETIC fixtures; these are not official data.

## Status
Implemented: layout/theme, SQLite schema (10 tables), reference import, hierarchy, explorer, tests.
Also implemented (v0.2): normalization (EN/FR/AR), exact + fuzzy + TF-IDF engine, individual and bulk classification, expert Accept/Modify/Reject with audit trail, CSV/Excel export, evaluate() for Top-1/Top-3.
Not yet: semantic layer, rule layer (notes import), bulk expert review.
Planned: mapping (v0.3), validation & quality (v0.4).

## v0.3
Implemented: national classification import, national→ISIC mapping (official table + exact/fuzzy/TF-IDF, mapping types as heuristic proposals), mapping Accept/Modify/Reject with audit trail, CSV/Excel export, Rev.4 vs Rev.5 comparison (official correspondence import; code-based fallback), mapping coverage on dashboard.
Not yet: semantic layer, rules layer, validation & quality module (v0.4).

## v0.4
Implemented: code validation (existence, level, hierarchy, revision compatibility), description checks (empty, too short, generic, multiple activities, duplicate, inconsistent; heuristic), optional code-vs-engine cross-check, quality dashboard from stored results (machine vs expert-validated), expert review queue with bulk accept/reject, audit trail, Excel quality report.
Not yet: semantic layer, rules layer (explanatory notes import), all-level Rev.4/Rev.5 comparison.
Note: re-import reference files installed with an earlier version, so division→section links are stored.

## v0.5 — Explanatory notes and local semantic layer
**Notes import** (Reference Data → Import explanatory notes): CSV/Excel with `code` + columns containing
`includes` / `excludes` / `explanatory`, or long format `code, note_type, text`. Install the structure first.
Inclusion notes enrich TF-IDF matching; exclusion notes trigger a warning (with the "see 0114" redirect) and
cap confidence at Medium. Notes are shown in the candidate cards.

**Semantic layer (optional, offline).** On a machine with Internet, once:

    pip install sentence-transformers
    python -c "from sentence_transformers import SentenceTransformer as S; S('sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2').save('data/models/multilingual-sentence-model')"

Copy the project (with that folder) to the offline machine, then tick "Use the local semantic layer".
Nothing is downloaded at runtime. Scoring: final = max(lexical, semantic); semantic cosines below 0.35 are ignored;
a candidate with no lexical support can never be High. These thresholds are heuristics: calibrate them with
`evaluate()` on an expert-validated test set before relying on them.

## v0.6 — Calibration
Settings & Documentation → Calibration, or `python scripts/calibrate.py --file test.xlsx --desc description --code expert_code --revision Rev.5 --holdout --save`.
Input: records already coded by experts (200+ advisable). It reports Top-1/Top-3 accuracy, inconclusive rate, observed accuracy per
confidence level, a coverage-vs-precision sweep and the most frequent confusions; compares configurations (notes on/off, semantic);
recommends High/Medium thresholds for a target precision; with `--holdout` verifies them on records not used for tuning.
Saved thresholds go to `data/calibration.json` and are loaded at startup (reset with the Reset button). `data/sample_calibration_SYNTHETIC.csv`
only shows the file format: it is NOT an expert-validated set.

## v0.7 — Interface FR/EN, all-level comparison, documentation
- Language switch (sidebar, *Language / Langue*): `utils/i18n.py` + `utils/translations_fr.py`. `tests/test_i18n.py` fails if a static UI string has no French entry. Not translated by design: export column names, technical engine errors, chart axes, data.
- Rev.4 vs Rev.5 comparison at class, group, division and section level (derived from the class-level official table).
- `docs/USER_GUIDE.md`, `docs/GUIDE_UTILISATEUR.md`, `docs/DEMO_SCRIPT.md`, `docs/SCRIPT_DEMO.md`.
- `tests/test_ui_smoke.py` runs the real app headlessly on every page in both languages (requires streamlit>=1.50).

## v0.7.1 — Reference folder auto-load
Files in `data/references/` (or `$ISIC_DATA_DIR/references/`) are loaded at startup when new or modified; names must contain Rev4/Rev5
(`ISIC_Rev5_structure.csv`, `..._notes.csv`, `ISIC_Rev4_to_Rev5_correspondence.xlsx`). CSV delimiter and encoding are auto-detected.
Re-importing a structure no longer leaves orphan notes. Set `ISIC_DATA_DIR` to keep the database across upgrades.

## v0.8 — New interface
Home page (hero, numbered module cards with live status, overview) and a horizontal module bar: the open module is expanded, the others
are compact; no sidebar. Theme in `views/_theme.py` and `.streamlit/config.toml` (light theme, telemetry off). System fonts only (no external request).
`tests/test_ui_smoke.py` drives the real app headlessly (home, every module, module bar, both languages). The visual rendering itself
(CSS: card hover, overlay click target, animations) depends on Streamlit's DOM and was not checked in a real browser.


## Version 0.9.0 — Stabilisation

This release focuses on reliability rather than adding new modules:

- Reworked module navigation with visible Streamlit buttons, larger responsive targets, and direct state updates.
- Removed the previous dependency on CSS-based invisible click overlays.
- Changed the home module cards to a two-column layout for better usability on narrow screens.
- Classifier cache keys now include source SHA-256 signatures and note/category counts, preventing stale engines after same-size reference replacement.
- Expert corrections in classification and mapping now require an ISIC class-level code.
- Manual reference imports clear stale classification outputs and refresh the reference scan.
- Calibration reset clears the saved calibration, restores runtime defaults, and refreshes the UI.

### Verification

- Python compilation: passed.
- Core automated tests: 33 passed in the available environment.
- Streamlit UI smoke tests: not executed in this build environment because Streamlit is not installed and package installation is unavailable. Run the included UI tests locally after installing `requirements.txt`.
- The official UNSD ISIC Rev.5 English structure supplied for this release is bundled under `data/official_sources/` for manual import. Rev.4 and explanatory notes still need to be supplied by the user.


## Version 0.9.1 — Official UNSD import compatibility

- Official UNSD headers (`ISIC Rev 5 Code`, `ISIC Rev 5 Title`) are recognized automatically.
- One-row-per-level structures are converted into a validated hierarchy without manual restructuring.
- CSV encodings and delimiters are detected; codes and leading zeroes are preserved.
- The exact uploaded UNSD Rev.5 English structure is included in `data/official_sources/` for manual import; it is not auto-loaded, to protect existing user databases during upgrades.
- Validation rejects malformed official hierarchies before replacing an installed revision.


## Version 0.9.2 — Official Rev.4 / Rev.5 reference integration

- Bundles the UNSD ISIC Rev.4 structure, Rev.5 structure and the 17 January 2025 Rev.4→Rev.5 correspondence workbook.
- Imports the Rev.4 `.txt` source as delimited text without renaming or editing the source.
- Imports the numeric four-digit correspondence codes (not the section-prefixed display codes) and retains both forms.
- Retains source titles, GSIM change types and official change descriptions.
- Validates all class codes against both installed revisions and checks complete class coverage for the official workbook before replacing an existing correspondence table.
- Adds database migration support for the expanded correspondence metadata.


## Version 0.9.3 — Intelligent Rev.4 / Rev.5 code explorer

- Adds a bidirectional code explorer: search a section, division, group or class in Rev.4 or Rev.5.
- Expands higher-level selections to descendant classes using the installed official hierarchy.
- Displays the corresponding classes from the opposite revision, original section-prefixed source codes, GSIM change types and official UNSD descriptions.
- Computes one-to-one, split, merge and many-to-many relationship labels from the class-level correspondence cardinalities. These labels are analytical summaries; GSIM source metadata is shown separately and unchanged.
- Displays the selected code's Section → Division → Group → Class path.
- Adds GSIM filtering to the revision-wide comparison and CSV/Excel export of filtered results.
- Adds unit/integration tests for forward and reverse exploration, hierarchy expansion and source metadata.


## Version 0.9.5 — paginated expert review

The Expert review queue now supports navigation through the complete pending dataset, with configurable pages of 100, 250, 500 or 1,000 records. Bulk rejection applies to all candidate alternatives for each selected source record. See `CHANGELOG_v0.9.5.md` for audit findings and validation details.


## Version 0.9.6 — classification confidence audit

The top-1/top-2 margin now uses the full ranking, even when only one candidate is displayed or the second candidate is below the display threshold. This prevents display settings from inflating the `High` confidence label. Input controls are validated, and the algorithm audit is documented in `docs/ALGORITHM_AUDIT_v0.9.6.md`. Similarity scores remain heuristic scores, not probabilities; empirical performance still requires an expert-coded benchmark.


## Version 0.9.7 — Data governance

See [CHANGELOG_v0.9.7.md](CHANGELOG_v0.9.7.md). The new **Data & History Management** module provides local SQLite backups, selective deletion of processing jobs, safe cleanup of undecided mapping proposals, and reference-folder diagnostics. Expert validation history and decided mapping records are preserved by these operations.


## Version 0.9.8 — GitHub & Render deployment readiness

- Login gate for hosted deployments, PBKDF2 password hashes, logout and environment-based configuration.
- Render Blueprint with persistent disk, health check and deployment startup script.
- Persistent data directory initialization and non-destructive seeding of bundled ISIC references.
- Git exclusions for databases, uploads, secrets and runtime artifacts.
- Hosted UI labels no longer claim that a Render deployment is fully local/offline.
- Deployment guide: [DEPLOYMENT_GITHUB_RENDER_FR.md](DEPLOYMENT_GITHUB_RENDER_FR.md).

**Security scope:** this is a single shared pilot login, not enterprise identity management. It does not include MFA, roles, per-user accounts or advanced rate limiting. Do not use confidential institutional data without the relevant authorization.
