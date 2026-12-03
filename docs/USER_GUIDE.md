# ISIC Intelligence Engine — User Guide (v0.7)

## 1. What it does, and what it does not
ISIC Intelligence Engine runs **locally** (no cloud, no external AI service). It helps you classify economic activities, map a national classification to ISIC, compare ISIC revisions and measure data quality.
**Golden rule:** everything the engine produces is a *suggestion*. Only records an expert has accepted or corrected (status *validated* / *modified*) count as approved. Similarity scores are not probabilities.

## 2. Install and start
    pip install -r requirements.txt
    streamlit run app.py
Navigation: the **Home** page shows the modules as numbered cards (step 1 = Reference Data); click a card to open it. While a module is open, the horizontal bar at the top shows all modules (the open one is expanded); the 🏠 button returns Home. Language: **EN | FR** toggle at the top right. Column names of exports stay in English by design.

## 3. First-time setup (Reference Data page)
The official ISIC Rev.4 and Rev.5 structures and the UNSD Rev.4→Rev.5 correspondence table are bundled under `data/official_sources/`, with reference copies under `data/references/`. Obtain future updates from UNSD (https://unstats.un.org/unsd/classifications/Econ).
**Easiest way — the reference folder.** Copy your files into `data/references/` and (re)start the app: it loads them automatically, once, and again only if a file changes. The file name must contain the revision: `ISIC_Rev5_structure.csv`, `ISIC_Rev4_structure.csv`, `ISIC_Rev5_notes.csv`, `ISIC_Rev4_to_Rev5_correspondence.xlsx`. The Reference Data page shows what was recognised, loaded or rejected, and a *Rescan* button. CSV files with `;` delimiter (Excel in French) are accepted.
**Upgrading:** the database lives in `data/`. A new version unzipped into a new folder starts empty (references reload automatically, but validation history does not). To keep everything, copy your old `data/` folder into the new one, or set the environment variable `ISIC_DATA_DIR` to a permanent folder.
Otherwise, import manually:

1. **Structure** for Rev.5 and Rev.4: CSV/Excel with `code, title` (optional `parent_code, level`). Keep section rows before their divisions.
2. **Explanatory notes** (optional but recommended): `code` + `includes` / `excludes` / `explanatory` columns, or `code, note_type, text`.
3. **Rev.4→Rev.5 correspondence** (ISIC Rev.4 vs Rev.5 page): the official table.
4. **Semantic model** (optional, offline): see README (v0.5). Needed for French/Arabic descriptions against English titles.
Every import records file name, URL, date and SHA-256 (*Source traceability*).

## 4. Daily use
**Classify one activity** (ISIC Classification → Individual): type a description, choose revision (Rev.5 default) and language. You get ranked candidates with score, confidence (High/Medium/Low), rationale, notes, and **Accept / Modify / Reject**. Modify checks that the code exists in the revision. Every decision is stored in the audit trail.
**Classify a file** (Bulk): upload Excel/CSV, choose the ID and description columns, run, download CSV/Excel. Results stay *suggested* until reviewed.
**Review** (Classification Validation → Expert review queue): filter by confidence, select, accept or reject in bulk. *Validate a dataset* checks codes you already have (existence, level, hierarchy, revision) and flags empty, generic, duplicate or inconsistent descriptions.
**Map a national classification** (National–ISIC Mapping): import → map (optionally with an official table) → review. Mapping types (one-to-one, one-to-many, many-to-one, partial, close, none) are *proposals*; one national code can have several ISIC codes.
**Compare revisions** (ISIC Rev.4 vs Rev.5): the module provides a revision-wide comparison by class, group, division or section, with filters for change type and official GSIM change type. The **Intelligent code explorer** searches a section, division, group or class from either revision, displays its hierarchy and lists corresponding classes in the other revision. One-to-one, split, merge and many-to-many relationship labels are computed from the official class-level links. GSIM types and descriptions are displayed separately as UNSD source metadata. Filtered results and code analyses can be exported to CSV or Excel. Without the official table, revision-wide comparison is limited to matching codes and titles and is explicitly labelled.
**Quality** (Data Quality & Reports): indicators are computed from stored results only; machine proposals and expert-validated records are shown separately; export the Excel report.

## 5. Reading confidence
- **High**: exact title match, or high score with a clear margin *and* lexical evidence, and no exclusion warning.
- **Medium / Low**: plausible but ambiguous: look at all candidates.
- **Inconclusive**: nothing reached the minimum similarity. The engine does not force a code.
- A semantic-only match is capped at Medium. An *exclusion* warning means the official notes may send this activity elsewhere ("see 0114").

## 6. Calibrate before you rely on it (Settings → Calibration)
Upload 200+ records already coded by experts. The tool reports Top-1/Top-3 accuracy, the inconclusive rate and observed accuracy per confidence level, recommends thresholds for a target precision, and checks them on a hold-out half. Apply to save `data/calibration.json`. Re-run after changing configuration (notes, semantic layer).

## 7. Limits
Not implemented: rule logic beyond inclusion/exclusion notes; translation of technical error messages and chart labels. Quality of results depends on the installed reference data and on description quality. Validate on your own register before any production use.

## 8. Troubleshooting
*Reference not installed* → import the structure. *All codes invalid* → re-import structure keeping section rows before divisions. *French/Arabic gives "inconclusive"* → install the multilingual model or import titles in that language. *Nothing happens after Accept* → reload the tab.
