# Algorithm audit — ISIC Intelligence Engine v0.9.6

## Scope

This review covers the source code for the classification pipeline: text preparation, exact matching, fuzzy similarity, TF-IDF, optional semantic similarity, explanatory-note handling, candidate ranking, confidence labels and the calibration workflow. It is a code-level audit. It is **not** an empirical validation of classification accuracy against a representative expert-coded national business register.

## 1. Classification pipeline as implemented

1. Input descriptions are normalized (Unicode normalization, lowercasing, accent/Arabic-diacritic handling, punctuation removal) and tokenized. Stopwords are removed for the input language and the reference-title language.
2. Exact matching compares the prepared input to prepared official class titles.
3. Fuzzy similarity is the mean of RapidFuzz `token_sort_ratio` and `token_set_ratio`, scaled to [0, 1].
4. TF-IDF similarity is the mean of word n-gram (1–2) and character n-gram (3–5) cosine similarities.
5. The lexical score is `0.4 × fuzzy + 0.6 × TF-IDF`.
6. If a local semantic encoder is enabled, cosine similarity is calculated against class-title embeddings. Values below 0.35 are suppressed; the combined score is the maximum of lexical and semantic scores. Exact title matches are then set to 1.0.
7. Candidates are ranked and filtered by the configured minimum score. The standard default is 0.25.

These values are similarity scores. They are not probabilities and must not be presented as the probability that a classification is correct.

## 2. Explanatory notes

- Inclusion notes are appended to the class title when constructing the TF-IDF reference documents. The title is repeated in that document, giving the title more textual weight than the inclusion text.
- Inclusion-note matches are detected by lexical token overlap and are added to the rationale. They are not a separate authoritative classification rule.
- Exclusion-note matches are detected by lexical token overlap. A detected exclusion is surfaced in the rationale and prevents a top-ranked candidate from receiving `High` confidence; it does not automatically delete the candidate or apply a redirect.
- Redirect-like numeric references are extracted from the exclusion text for display. They are not independently checked as a complete rule graph.

Consequently, explanatory notes improve retrieval and review, but they do not yet implement the full logical semantics of the official inclusion/exclusion notes.

## 3. Confidence logic

The default heuristic thresholds are:

- `High`: rank 1, lexical support (or exact match), no detected exclusion, and either an exact match or score ≥ 0.75 with a top-1/top-2 margin ≥ 0.15.
- `Medium`: score ≥ 0.45 when the `High` conditions are not met.
- `Low`: score below 0.45 but still above the minimum candidate-display threshold.
- `Inconclusive`: no candidate reaches the minimum threshold.

A semantic-only proposal cannot be `High` because it lacks the required lexical support. These labels remain heuristic until calibrated and tested on expert-validated records.

## 4. Defect corrected in v0.9.6

### Confidence margin depended on display settings

Previously, the top-1/top-2 margin was calculated from the candidate list after applying `top_k` and the minimum-score filter. With `top_k=1`, or when the second-ranked class fell below the display threshold, the second score was treated as zero. This could inflate the margin and incorrectly promote a close top-1 proposal to `High`.

The engine now calculates the margin against the actual second-ranked class across the full class ranking, independently of the number of candidates displayed and the minimum-score filter. Stable sorting is used to make tied rankings reproducible. Input validation was also added for `top_k`, batch `chunk`, and `min_score`.

A regression test reproduces the hidden-runner-up case (0.80 versus 0.70, with `top_k=1` and a 0.75 display threshold) and verifies that the result is `Medium`, not `High`.

## 5. What has not been established

The source and synthetic unit tests do not establish:

- Top-1 or Top-3 accuracy on Tunisian national activity descriptions;
- performance by language (Arabic, French, English), sector, or ISIC class;
- whether the current 0.4/0.6 fuzzy/TF-IDF weighting is optimal;
- whether the semantic model improves real-world results;
- whether the 0.35 semantic floor or 0.30 lexical-support threshold is appropriate;
- the precision or recall of inclusion/exclusion-note detection;
- calibrated reliability of the `High`, `Medium` and `Low` labels.

The optional semantic layer uses class-title embeddings in the current implementation; it does not embed the explanatory notes. Its actual multilingual quality depends on the locally installed model and must be measured, not assumed.

## 6. Recommended empirical evaluation protocol

Before changing weights or thresholds, prepare a reference sample in which each record has an expert-confirmed ISIC class for the target revision. A useful initial benchmark is at least 200 records, with broader coverage preferred. Include short and long descriptions, ambiguous/multiple activities, common and less common classes, and each operational input language.

1. Remove or group duplicate/near-duplicate descriptions before splitting, so equivalent records do not leak across development and hold-out sets.
2. Split by business/entity or duplicate group, not merely by row, into a development set and a genuinely unseen hold-out set.
3. Compare: lexical only; lexical plus inclusion/exclusion notes; and lexical + notes + local semantic model.
4. Report Top-1 accuracy, Top-3 accuracy, coverage/abstention rate, precision among answered records, precision and sample size for each confidence band, and the most frequent expert/proposal confusions.
5. Report results separately by language and broad economic sector. Include class-level results where sample sizes are sufficient.
6. Choose thresholds on development data only. Publish final performance using the untouched hold-out set.
7. Keep an expert review step for all suggestions; do not convert similarity scores into probabilities without a separate probability-calibration study.

## 7. Recommendations

- Keep the current fuzzy/TF-IDF weights unchanged until a representative expert-coded benchmark exists.
- Treat exclusion-note matches as mandatory review warnings; do not implement automatic redirects until note structures and code references are parsed and validated against the official notes.
- Add semantic model identity/version information to the embedding-cache key before routinely replacing local models.
- Extend benchmark evaluation to grouped/stratified splits and per-language/per-sector reporting.
- Preserve the distinction between machine proposal, similarity score, confidence heuristic and expert-validated final code.
