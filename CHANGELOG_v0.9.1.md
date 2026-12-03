# ISIC Intelligence Engine — v0.9.1

## UNSD reference import compatibility
- Recognizes official UNSD headers such as `ISIC Rev 5 Code` and `ISIC Rev 5 Title`.
- Reads CSV files encoded as UTF-8, UTF-8 with BOM, Windows-1252 and Latin-1, with automatic delimiter detection.
- Reconstructs Section → Division → Group → Class parent links from the official one-row-per-level sequence.
- Preserves codes as text (including leading zeroes) and no longer removes periods from structure codes.
- Normalizes non-breaking spaces in titles for clean display while retaining wording.
- Validates duplicate codes, code patterns, level consistency and parent relationships before replacing an installed structure.
- Includes the exact UNSD ISIC Rev.5 English structure file supplied for this release under `data/official_sources/` for manual import. It is kept outside the auto-load folder to avoid replacing an existing database during upgrade.

## Validation
- Official uploaded Rev.5 structure: 830 rows; 22 sections, 87 divisions, 258 groups and 463 classes.
- No duplicate codes; every division/group/class has a valid parent in the source sequence.
