# CareerRadar Phase 3.6 — Checkpoint B

## What changed

Checkpoint B extends the approved Checkpoint A.1 shell, dashboard, and application pipeline with consistent Explorer, recommendation, and read-only operations layouts. Saved jobs, career profile, preferences, account, and sign-in reuse the same heading, surfaces, compact actions, status colors, and responsive behavior. No backend, API, matching, authentication, persistence, or authorization behavior was added.

The Explorer now presents quick filters and search in a compact toolbar with advanced filters available progressively, plus a desktop results/detail split and a focused mobile detail view. Recommendations use actual owner-scoped results and compatibility evidence. The operations overview summarizes data available from the read-only operational APIs and links to existing source-history views. Collection diagnostics remain sanitized and no operational write actions are exposed. Existing application outcome colors now use the shared stage tokens.

## Visual evidence

- [Reference comparison](screenshots/phase-3-6/checkpoint-b/comparison.html)
- [Explorer · desktop English light](screenshots/phase-3-6/checkpoint-b/desktop-explorer-en-light.png)
- [Recommendations · desktop English light](screenshots/phase-3-6/checkpoint-b/desktop-recommendations-en-light.png)
- [Operations · desktop English light](screenshots/phase-3-6/checkpoint-b/desktop-operations-en-light.png)
- [Screenshot and Axe results](screenshots/phase-3-6/checkpoint-b/browser-results.json)

The gallery includes 19 settled captures: desktop candidate/admin screens, Hebrew RTL and dark-mode mobile screens, Explorer filters/detail, tablet Explorer, and a 320-pixel sign-in view. The comparison HTML shows the original Explorer, Recommendations, and Admin references beside their actual rendered screens. It loads the six original local references from `docs 2/design-references/phase-3-6/`.

The synthetic fixture currently contains one eligible recommendation and only a few collection runs; it cannot populate the reference mockups' four recommendation cards, market-wide metrics, or month-long trends. The implementation intentionally shows the available result and persisted values without padding or fabricated data. Likewise, job benefits and descriptions appear only when a source record contains them.

## Verification

- Frontend production build and TypeScript: passed.
- Frontend ESLint: passed with zero warnings.
- Prettier check: passed.
- Component tests: 18 passed.
- Full-stack desktop/mobile Playwright: 38 passed, including PostgreSQL/FastAPI operations, candidate, recommendation, application, and viewport scenarios.
- Backend deterministic, contract, migration, and integration suite against disposable PostgreSQL: 182 passed; one existing Authlib deprecation warning.
- Backend Ruff: passed; format check: 109 files already formatted; strict mypy: 58 source files, no issues.
- Dependency audit: `npm ci` reported 0 vulnerabilities across 220 packages.
- Browser acceptance capture: 19 screens, 0 axe-core WCAG 2.0/2.1/2.2 A/AA violations, 0 browser page errors, and no document horizontal overflow at captured viewports.
- `git diff --check`: passed.

These axe-core results cover the tested pages and rules; they do not constitute a complete manual accessibility certification. No separate contrast-ratio audit was run in Checkpoint B.

## Review state

Checkpoint B received product-owner visual approval. Final Phase 3.6 stabilization is complete on the existing feature branch. PR #19 remains in draft and must not be merged until the owner explicitly approves merging.

Final stabilization restored the approved radar mark, added the keyboard-focusable and bilingual CV selection surface without changing upload validation or persistence, and prevented text fragments in Hebrew recommendation notes from wrapping independently. See [the final Phase 3.6 acceptance report](phase-3-6-visual-identity.md) for final regression and CI evidence.

## Local preview

The synthetic preview is left running at [http://127.0.0.1:3136/en](http://127.0.0.1:3136/en). Sign in using the local mock identity screen and choose **Fixture candidate** to view personal screens; choose **Fixture administrator** to view the read-only operations workspace. Backend: `http://127.0.0.1:8196`. Stop the preview with Ctrl+C in its running process. Its PostgreSQL volume is disposable local synthetic data.
