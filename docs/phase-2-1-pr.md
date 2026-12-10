# Draft PR — Harden synthetic job intelligence and validate search at scale

**Base** `main` at `6404819dbd988e0793de30cf55ee5974a63c48c9`

**Head** `feat/phase-2-job-intelligence`

## Summary

- Preserve canonical identity when older postings are backfilled, keep merge and split membership history, and preserve the identity-bearing order of repeated URL parameters.
- Batch full PostgreSQL projection rebuilds and refresh affected fixture companies atomically on import. Add separate discovery timestamps and visibility indexes through Alembic.
- Extend the opt-in preview with company, provider, status, date, and newest-first search. Keep the posting's publication date separate from discovery, and require combined provider and status filters to match the same posting.
- Add reproducible development and holdout evaluation with independent opportunity labels, plus a local PostgreSQL benchmark outside deterministic CI.

## Review notes

Review the prior Phase 1.2 documentation and the initial Phase 2 implementation as separate commits. Review the acceptance fixes and their tests before the evaluation harnesses. Rebuilds and fixture operations are synthetic only. The preview remains opt-in.

The 50,000-job local latency target passed. The holdout exposed false merges from corrupted requisition evidence and search misses on bilingual paraphrases. Keep Phase 3 gated while those quality issues remain open. Live-provider and commercial approval remain separate.

## Verification

See the [acceptance report](phase-2-1-acceptance.md) for tested API behavior, migration paths, exact results, benchmark workload, and failing examples. See the [run evidence](phase-2-1-evidence.json.gz) for measured details and full PostgreSQL plans.
