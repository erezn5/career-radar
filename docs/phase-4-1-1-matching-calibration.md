# Phase 4.1.1 — Matching quality calibration

## Frozen selection

The [corpus and protocol](../tests/fixtures/matching_calibration/README.md)
were committed in `6645f0b` before scoring. The historical matcher, protocol,
frozen labels, and command remain reproducible from baseline
`3026170d1829271eb4263252f25b18b4eb8488e1`. The same Phase 4.1 command still
returns Precision@3 0.4815, Recall@3 0.9074, and NDCG@3 0.9567. Those
historical results are separate from the new holdout.

Version 2 uses the existing weights and five-point score steps. It ranks by
that score, fraction of confirmed mandatory requirements, count of evidenced
qualifications, direct role evidence, then stable posting ID. The engine
retains exact internal arithmetic for analysis. The precision ablation must
still honor the mandatory uncertainty ceiling when sorting.

Related role evidence is limited to explicit family pairs and requires at
least half of the listed mandatory skills to be confirmed, with at least
one confirming skill. Direct role experience is still required to count
tenure in a posting's role. A result supported by transferable skills,
without a confirmed role in the posting's family, is capped at 75. This
avoids assigning strong confidence to overlap alone. An unknown
professional signal contributes 1/4 rather than the previous 1/2. Its
evidence status remains unknown. Preference contributions and the
mandatory conflict rule retain their version 1 semantics. The default
configuration continues to require the existing synthetic-only opt-ins.
No persistent candidate ranking or recommendation endpoint is added.

## Development ablations

| Variant | Precision@3 | Recall@3 | NDCG@3 | Weak scores ≥80 |
| --- | ---: | ---: | ---: | ---: |
| Version 1 | 0.6500 | 0.8083 | 0.8913 | 0 |
| Internal precision alone | 0.6500 | 0.8083 | 0.8913 | 0 |
| Evidence ties alone | 0.6500 | 0.8083 | 0.8913 | 0 |
| Related roles alone | 0.6833 | 0.8500 | 0.9024 | 2 |
| Transfer confidence cap alone | 0.6500 | 0.8083 | 0.8913 | 0 |
| Conservative unknown alone | 0.6500 | 0.8083 | 0.8907 | 0 |
| Related roles and transfer cap | 0.6667 | 0.8333 | 0.9014 | 0 |
| Related roles, cap and evidence ties | 0.7000 | 0.8667 | 0.9172 | 0 |
| All investigated changes | 0.7000 | 0.8667 | 0.9166 | 0 |
| **Selected version 2 without exact-score ordering** | **0.7167** | **0.8833** | **0.9214** | **0** |

Exact-score ordering did not improve either isolated baseline and lost one
relevant placement when added to the selected combination. Evidence ties
contributed two placements when added to related roles and the cap.
Conservative unknown handling added one further placement in that
combination. The transfer cap removed the two unsafe high scores produced
by adjacency. This selection used the development set and preserves the
fresh holdout for one evaluation.

## Root causes and controls

- The historical cutoff had five rounded ties, two containing both relevant
  and weak vacancies. Exact precision alone preserved the miss. Reversing
  the ID order recovered two relevant placements (precision 0.5556).
  Evidence-based ties recovered the same placements and raised historical
  NDCG from 0.9567 to 0.9852. The development set also had four rounded
  cutoff ties, one with mixed relevance. Reversing IDs lost one development
  placement. ID order is now the final tie-break.
- Related roles improved development precision from 0.6500 to 0.6833 before
  the transfer cap, but the two weak high scores disqualified that variant.
  The cap keeps evidence of a skill from implying direct employment history.
- Weight sensitivity is diagnostic. Reducing just the skill weight from 30
  to 1 lowered development precision to 0.5333 and NDCG to 0.8321.
  Reducing just the role weight from 30 to 1 lowered precision to 0.6000 and
  NDCG to 0.8131 and introduced five weak high scores. Reducing preference
  weight from 10 to 1 gave unchanged precision and NDCG of 0.8861.
  Confirmed skills and experience therefore have independent ranking value.
- The development baseline had unresolved mandatory requirements in 450 of
  504 comparisons, 20 scored comparisons with unclear mandatory text, and
  242 unscored comparisons. Missing evidence reduction alone slightly
  lowered NDCG. Its benefit came after introducing corroborated related
  roles and evidence ties. Insufficient or ambiguous posting text still
  remains a constraint on what the engine can explain.
