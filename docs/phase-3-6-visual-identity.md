# Phase 3.6 — Visual Identity & My Career Pipeline

## Baseline audit

The Playwright baseline used the running application at
`d293bbd9a0cfda5d661d9a100a63ae632b8608e8`, Chromium, disposable PostgreSQL,
FastAPI, Next.js, and the loopback identity provider. The 34 browser cases
passed. Screenshots were taken after content settled.

| Area | Observed in the baseline | Direction |
| --- | --- | --- |
| Dashboard | A dark green banner, global counts, and a small activity chart occupy the first screen. Recently discovered jobs sit below. | Make search the first action, show jobs immediately, and give signed-in candidates a progress panel. |
| Explorer | On a 390 px viewport, advanced filters occupy most of the first screen. Results compete with panels and badges. | Keep query input and sort accessible, collapse secondary filters on small screens, and preserve the desktop split view. |
| Saved jobs and applications | Separate pages have no shared picture of progress. Closed outcomes appear as ordinary status options. | Use a dedicated pipeline with status lanes, date and notes, and an alternate list. Keep bookmarks and tracked submissions independent. |
| Recommendations | Cards make scores and evidence available, but mix an explanation, timestamp, and actions in the same hierarchy. | Make compatibility and one strength easy to scan. Keep unknown requirements visible and additional evidence expandable. |
| Career profile | Review and editing use generic cards and the same saturated action styling as navigation. | Use the shared neutral surfaces and prioritize the next editable step. |
| Operations | Even healthy totals and operational exceptions receive similar prominence. | Lead with readiness and actionable issues, with links to the existing read-only monitors. |

There was no pipeline board in the baseline. The saved and applications
captures show the two views it builds on.

## Visual concept

Use cool neutral backdrops and navy text with blue for navigation and
primary interactions. The radar mark uses blue and violet. Emerald marks positive states.
Violet identifies recommendations, amber identifies work in progress, and
rose-red identifies errors and closed states. Text and status labels carry
meaning independently of color. Light and dark palettes share the same
semantic CSS token names. Cards, segmented views, focus indicators, and a
limited set of elevations reuse the existing CSS conventions.

The dashboard puts search and discoveries above the fold and reserves the
side column for personal progress, the gated recommendation preview, and job
categories. The pipeline offers a board and list built from the same owner
records. Cards show stable job references and keep dates, outcomes, and notes.
The mobile board scrolls horizontally, with stage navigation and a compact
list available at every width.

## Pipeline architecture

The board uses dnd-kit for mouse and touch dragging, with a card preview,
destination indicators, and edge scrolling. The Move control works with the
keyboard and touch and shares the same server path. A dialog confirms that a saved application was already submitted,
with a date. Closed stages require an explicit rejected or withdrawn outcome.

Existing saved and application tables hold all state. Existing list endpoints
support owner-scoped search and status filtering. The pipeline suppresses a
bookmark from its Saved lane when the candidate tracks that current canonical
opportunity. The bookmark remains available under Saved Jobs. New application
writes are serialized for an owner and check current canonical membership.
Existing history remains attached to its original posting ID.

A status-only PATCH uses the existing workspace auth, browser-origin, and
loopback checks. It compares the previous stage in the database and preserves
the recorded application date and notes. Ordinary stage moves show immediately
and refresh from the server after a confirmed write. Failed updates roll back,
and conflicts offer a reload to show the current persisted state. The
pipeline uses the existing database schema.

## Before gallery

- Dashboard [desktop](screenshots/phase-3-6/before/desktop-en-dashboard-light.png) · [mobile](screenshots/phase-3-6/before/mobile-en-dashboard-light.png)
- Job Explorer [desktop English](screenshots/phase-3-6/before/desktop-en-search-light.png) · [mobile Hebrew dark](screenshots/phase-3-6/before/mobile-he-search-dark.png)
- Personal workspace [saved jobs](screenshots/phase-3-6/before/desktop-workspace-saved-en.png) · [applications](screenshots/phase-3-6/before/desktop-workspace-applications-en.png) · [mobile applications](screenshots/phase-3-6/before/mobile-workspace-applications-en.png)
- Recommendations [desktop English](screenshots/phase-3-6/before/desktop-recommendations-en.png) · [mobile Hebrew](screenshots/phase-3-6/before/mobile-recommendations-he.png)
- Career Profile [desktop English](screenshots/phase-3-6/before/desktop-career-profile-cv-review-en.png) · [mobile Hebrew](screenshots/phase-3-6/before/mobile-career-profile-cv-review-he.png)
- Operations [desktop English](screenshots/phase-3-6/before/desktop-admin-en-desktop.png) · [mobile Hebrew](screenshots/phase-3-6/before/mobile-admin-he-mobile.png)

## Working concept for owner review

Playwright exercised the concept on the actual synthetic stack. The desktop
test moved cards by dragging in English and Hebrew. The mobile test used the
move controls. Both tested confirmation, persistence, the board and list,
duplicate prevention, and recovery from a rejected update.

- Dashboard [desktop light](screenshots/phase-3-6/concept/desktop-en-dashboard-light.png) · [mobile light](screenshots/phase-3-6/concept/mobile-en-dashboard-light.png) · [signed-in Hebrew dark](screenshots/phase-3-6/concept/desktop-dashboard-signed-in-he-dark.png)
- Pipeline [desktop board](screenshots/phase-3-6/concept/desktop-pipeline-board-en.png) · [desktop list](screenshots/phase-3-6/concept/desktop-pipeline-list-en.png) · [mobile Hebrew board](screenshots/phase-3-6/concept/mobile-pipeline-board-he-dark.png) · [mobile Hebrew list](screenshots/phase-3-6/concept/mobile-pipeline-list-he-dark.png)

## Implementation and integration review

- Saved promotions require the candidate to confirm an already submitted application. Moving a tracked application never changes its bookmark, date, notes, or posting ID. Rejected and Withdrawn remain separate stored states under Closed.
- The PATCH contract accepts `status` and `previous_status`. It returns 204 for a successful move or retry already at the target, 409 for a stale status, and 404 for an unowned record. Every request derives its owner from the session. FastAPI checks the browser origin for writes and returns non-cacheable workspace responses.
- The pipeline uses Search and Stage filters backed by the existing API. Results paginate at 50 saved jobs and 50 tracked applications per page. A move uses the current view's server response. The UI announces success or failure and puts focus on that message. The same action supports drag, keyboard, and touch.
- Recommendations remain behind the existing opt-in flags. The cards distinguish direct role evidence, transferable experience, and professional category alignment from v2 evidence. The matching algorithm, thresholds, and QA limitations from [Phase 4.2](phase-4-2-recommendations.md) are preserved. Pipeline score badges appear when the current recommendation response contains evidence for that canonical vacancy.
- System readiness, stale enabled sources, pending anomalies, and recent failed or degraded attempts link to the existing read-only views. Recent issue links use the ten most recent runs. Discovery and closure counts are synthetic posting lifecycle events over seven UTC days, separate from the current inventory. The mock identity stack seeds persisted run and event fixtures.
- The local preview launcher installs locked dependencies, applies the migration chain, and starts Next.js and FastAPI on loopback. Its seeded mock candidate has a profile and a populated pipeline. The database lasts for the preview process and is removed on shutdown. See [local startup](../README.md#run-the-complete-app-locally).

## Test evidence

The final suite covers desktop dragging in English and Hebrew, mobile move
controls, keyboard disclosure and focus return, confirmation and cancellation,
refresh persistence, stale moves, duplicate prevention, board/list consistency,
search and stage filters, closed outcomes, owner isolation, reduced motion, and
Axe WCAG A and AA checks. The explorer layout was tested at 390, 768, and
1440 CSS pixels. Checked technical boundaries include candidate and admin
ownership, CSRF, non-cacheability, synthetic fixture scope, and the unchanged
matching gates.

- Python: 182 tests, including four migration tests. The locked Ruff, format, and mypy gates passed.
- Frontend: 18 component and contract tests. TypeScript, ESLint, formatting, and production build passed.
- Playwright: 38 local desktop and mobile cases, including 20 with PostgreSQL, FastAPI, and Next.js. Remote CI passed 18 frontend browser cases and 20 full-stack cases.
- Audits: 47 Python packages had no known vulnerabilities or adverse project statuses. npm reported no vulnerabilities. No dependencies or migrations were added.

The first PR full-stack run passed both pipeline cases and exposed a duplicate
Hebrew sign-in label after mobile sign-out. The dashboard now labels its
pipeline entry separately from primary navigation, and the regression checks
both destinations.

Drag and drop was verified on Chromium desktop and in mobile emulation. The
Move control provides a keyboard and touch alternative. Performance with large personal
workspaces and other browser engines remains unmeasured. The signed-in
operations preview remains local and synthetic. Production acceptance remains
separate.

## Final stabilization

Checkpoint A.1 and Checkpoint B received visual approval. The final pass
restores the previously approved Lucide Radar brand mark, improves the
localized CV picker while retaining the same native file input and upload
request, and groups Hebrew recommendation helper text into a single
wrapping unit. It also adds regressions for selected-file feedback and the
Hebrew mobile card layout. No feature, API, dependency, matching, database,
authorization, or persistence changes were made.

- Backend CI passed on stabilization commit `1709e7e`, with 182 tests and no known vulnerabilities or adverse project statuses across 47 packages. [Backend run 66](https://github.com/erezn5/career-radar/actions/runs/50631012042)
- Frontend CI passed on the same commit, with 18 component and contract tests, 18 browser tests, 20 full-stack tests, and zero npm vulnerabilities. [Frontend run 45](https://github.com/erezn5/career-radar/actions/runs/50631012103)
- Local checks passed for 182 backend tests, 18 frontend component tests, and 38 Playwright cases. Ruff, formatting, strict mypy, TypeScript, ESLint, Prettier, production build, and npm audit passed. Local Ruff excluded the unrelated untracked `interview.py`. CI ran on the complete tracked tree.
- Axe reported zero WCAG 2.0/2.1/2.2 A/AA violations across 19 settled screens. No page errors or document overflow appeared at the sampled sizes. Full manual accessibility conformance remains unverified.

The owner approved final visual acceptance at `abee4abed3d4e19702d606357d6705095f0896b0`.
[PR #19](https://github.com/erezn5/career-radar/pull/19) merged into `main` as
`10af869c12e21501cce613c3562352751ef9e53f`. The merge tree matched the tree
tested before merge. Post-merge CI passed 182 backend tests, including four
migration tests, 18 component and contract tests, and 38 browser cases (20
full-stack). Python reported no known vulnerabilities or adverse project
statuses across 47 packages, and npm reported zero vulnerabilities.
[Backend CI](https://github.com/erezn5/career-radar/actions/runs/50641640707)
· [Frontend CI and artifacts](https://github.com/erezn5/career-radar/actions/runs/50641640741).

React Doctor's changed-file scan reported 29 heuristic findings (score 62/100): mostly component-complexity and maintainability suggestions, with 2 interaction/accessibility heuristics. The card-level pointer handler supports the approved whole-surface drag interaction; the dialog click handler dismisses only backdrop clicks. Both paths are covered by browser tests and Axe checks. Async CV/profile handlers disable their controls while busy. The remaining date-initialization warning concerns the existing application-date defaults; no hydration errors appeared in browser verification. No broad component refactor was made in this stabilization pass.

## Final screenshot gallery

The refreshed Checkpoint B captures show the final radar logo and CV picker
across the Explorer, recommendations, personal workspace, authentication, and
operations pages. See the
[side-by-side comparison against the three original design references](screenshots/phase-3-6/checkpoint-b/comparison.html),
[complete Checkpoint B gallery](screenshots/phase-3-6/checkpoint-b/), and
[browser/Axe results](screenshots/phase-3-6/checkpoint-b/browser-results.json).

The refreshed gallery uses 1487 × 1058 for desktop, 820 × 1024 for tablet, and
390 × 844 for mobile, with a compact sign-in capture at 320 × 700. The table below
contains earlier Phase 3.6 captures. The approved dashboard and pipeline are also
shown in the [reference alignment gallery](screenshots/phase-3-6/reference-alignment/)
and [drag recording](screenshots/phase-3-6/reference-alignment/pipeline-drag.webm).

| Screen | Desktop | Mobile |
| --- | --- | --- |
| Dashboard | [English light](screenshots/phase-3-6/after/desktop-en-dashboard-light.png) | [English light](screenshots/phase-3-6/after/mobile-en-dashboard-light.png) · [Signed-in Hebrew dark](screenshots/phase-3-6/after/mobile-dashboard-signed-in-he-dark.png) |
| Job Explorer | [English light](screenshots/phase-3-6/after/desktop-en-search-light.png) · [Job details](screenshots/phase-3-6/after/desktop-backend-job-details.png) | [Hebrew dark, collapsed filters](screenshots/phase-3-6/after/mobile-he-search-collapsed-dark.png) |
| Pipeline board | [English light](screenshots/phase-3-6/after/desktop-pipeline-board-en.png) | [Hebrew dark](screenshots/phase-3-6/after/mobile-pipeline-board-he-dark.png) |
| Pipeline list | [English light](screenshots/phase-3-6/after/desktop-pipeline-list-en.png) | [Hebrew dark](screenshots/phase-3-6/after/mobile-pipeline-list-he-dark.png) |
| Recommendations | [English light](screenshots/phase-3-6/after/desktop-recommendations-en.png) | [Hebrew light](screenshots/phase-3-6/after/mobile-recommendations-he.png) |
| Career Profile | [English light](screenshots/phase-3-6/after/desktop-career-profile-cv-review-en.png) | [Hebrew light](screenshots/phase-3-6/after/mobile-career-profile-cv-review-he.png) |
| Operations | [English light](screenshots/phase-3-6/after/desktop-admin-en-desktop.png) | [Hebrew light](screenshots/phase-3-6/after/mobile-admin-he-mobile.png) |
