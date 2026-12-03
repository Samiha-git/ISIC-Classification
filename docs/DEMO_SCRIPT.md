# Demo script — 20 minutes for national statistical offices (EN)

## Before the day (mandatory)
- [ ] Official **Rev.5 and Rev.4** structures, **notes** and the **correspondence table** imported (Reference Data). The tool ships with no official data.
- [ ] 15–20 real, anonymised descriptions from your own register (mix: clear, vague, French, Arabic, a typo, one empty). `data/sample_*_SYNTHETIC.csv` only shows the format.
- [ ] A small national classification file (20–30 codes) for the mapping step.
- [ ] If you show Arabic/French vs English titles: multilingual model installed; test it first.
- [ ] Calibrate on an expert-coded set **before** quoting any accuracy. Never show numbers you have not measured.
- [ ] Rehearse offline (airplane mode) to prove the local claim. Keep a screen recording as fallback.

## Storyline
| Min | Screen | Say | Do |
|---|---|---|---|
| 0–2 | Home page | "Local-first: data never leaves this laptop. Everything is a suggestion until an expert validates it." | Point to the offline indicator; show reference sources with hash and date. |
| 2–6 | Classification → Individual | "One description, several candidates, with a reason." | Type a clear activity (High). Then a vague one (Medium/Low, several candidates). Then gibberish: **Inconclusive — it refuses to guess.** Accept one, Modify another to a wrong code (rejected by the checker). |
| 6–9 | Individual with notes | "Official exclusion notes are used." | Use a case that triggers an **EXCLUSION** warning ("see 0114"); show confidence capped. |
| 9–11 | Bulk | "Your register file, in one pass." | Upload the 20-row file, run, show the 12-column output, download Excel. Show the French/Arabic rows (semantic layer on/off). |
| 11–14 | National–ISIC Mapping | "Not everything is one-to-one." | Import the national file, run mapping, filter on *One-to-many* and *Partial*. Accept/Modify two rows; show the audit trail. |
| 14–16 | Rev.4 vs Rev.5 | "Official correspondence, at every level." | Show Division level: split/merged/new; then Class level. |
| 16–18 | Validation & Quality | "Quality indicators come only from processed records." | Show the dashboard: machine proposals vs expert-validated; export the report. |
| 18–20 | Calibration | "We measure before we trust." | Show Top-1/Top-3, accuracy per confidence level, hold-out check. |

## Questions you will get
- **How accurate is it?** "It depends on your register. We measure it on expert-coded records and set thresholds for a target precision." Quote only numbers you measured.
- **Is it AI / does it send data out?** Classical text matching plus an optional local model; no external service; works offline.
- **Is it official?** No. Suggestions, expert validation and an audit trail; reference content is the UNSD's, imported by you.
- **Arabic?** Supported through the optional multilingual model; needs calibration on Arabic data.
- **Other national classifications?** Any, through import; the mapping is a proposal for experts.
- **What is missing?** Rule logic beyond inclusion/exclusion notes; chart labels and technical errors are English only.

## If something breaks
Switch to the recording; say "live demos on a clean laptop are what we are testing". Do not improvise results.
