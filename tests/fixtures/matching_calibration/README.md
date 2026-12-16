# Phase 4.1.1 calibration protocol

The corpus contains 42 distinct fictional profiles and 48 fictional vacancies.
Each split compares all 21 profiles with its own 24 vacancies (504 pairs per
split). Development and holdout share no profile or vacancy. Each vacancy
describes a different work assignment. The labels use confirmed experience,
the assignment, qualifications and actual availability. They were assigned
before scoring and independently of the model outputs, keyword overlap, rules
and weights. The same author wrote the synthetic scenarios and their reference
judgments. There is no independent human annotation or outcome validation.

Each profile's `grades` array aligns with the vacancy order in its file.
A grade of 3 means direct credible fit, 2 means a credible adjacent role or
direct fit with open questions, 1 means low relevance, and 0 means unrelated
or a confirmed incompatibility. The brief rationale summarizes the
candidate's scope. The independently listed `mandatory_conflicts` must all
produce an explicit mandatory mismatch with no score. The explanation
checks require the expected status and source field reference. They cover
matches, omissions, hard conflicts and ambiguous postings. Sparse profiles
with no relevant placements still count in safety checks and appear in the
per-profile report.

Use the Phase 4.1 macro Precision@3, Recall@3 and NDCG@3 definitions.
Precision counts empty positions as nonrelevant. Candidates with no relevant
vacancy have undefined precision and recall. NDCG includes any candidate
with nonzero ideal DCG and uses exponential gain. Report aggregate metrics
and metrics by candidate and declared role group. Report deterministic
95% percentile bootstrap intervals over profiles, with 2,000 resamples
using seed 411. These intervals reflect variation within the synthetic sample.
They cannot capture model, annotation or population uncertainty.

The comparator is version 1 with rounded scores and ID ordering, plus the
unchanged literal Jaccard keyword baseline. Compare one factor at a time on
development: exact internal precision, evidence tie-breaking, supported
adjacency, non-direct transfer confidence, and conservative unknown scoring.
Also report their combined behavior. Retain ranking changes supported by
development metrics or an observed safety correction. Prefer precision, then
NDCG, then recall, with safety checks required. Keep changes minimal and record
choices before opening new holdout scores. Quantify historical tie
sensitivity and the role, skill, and preference weight sensitivities
separately. The original holdout is historical regression evidence.

## Gates for the fresh holdout

- Precision@3 ≥0.50, Recall@3 ≥0.80 and NDCG@3 ≥0.80.
- NDCG@3 improvement over the keyword baseline ≥0.05.
- Zero high scores (80 or higher) among grade 0–1 pairs.
- All independently labeled mandatory conflicts recognized and zero conflicts scored.
- Every labeled explanation status and field reference correct.

Evaluate against the unrounded metric and report four decimals. These are
synthetic gates. Preserve the fresh holdout after opening it, including any
failed gates. A subsequent algorithm change requires another independently
labeled holdout before another acceptance claim.
