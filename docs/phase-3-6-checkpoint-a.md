# Phase 3.6 — Checkpoint A: Visual Concept

Checkpoint A replaces the shell, dashboard, and career pipeline on the existing Phase 3.6 branch. It is a functioning local concept built on synthetic fixtures, not a static mockup. The Job Explorer and the remaining candidate and admin routes are intentionally outside this checkpoint; the direction needs owner review before those screens are transformed.

## Run the concept

From the repository root, run `sh checks/local-preview.sh`. It starts an isolated PostgreSQL database, FastAPI, the Next.js production build, and a loopback mock identity provider with synthetic data. Open [http://127.0.0.1:3130/en](http://127.0.0.1:3130/en) or [http://127.0.0.1:3130/he](http://127.0.0.1:3130/he). Sign in through the local fixture identity to see candidate workspace data. The preview is local-only; it makes no ATS requests. Stop it with Ctrl+C. The preview script removes only its own disposable database volume when stopped.

## Direction and decisions

- An ink-indigo navigation rail anchors a white, cool-lilac canvas. Indigo and blue mark primary actions, violet marks recommendations and interview progress, emerald indicates positive outcomes, and amber/rose remain reserved for pending/error states. Light and dark semantic tokens live in `apps/frontend/app/product.css`.
- The desktop shell has grouped, collapsible navigation, account/theme/language controls, and a responsive mobile drawer plus bottom quick navigation. Hebrew uses logical layout properties and RTL direction.
- The dashboard leads with job discovery and a custom orbital illustration, followed by real candidate workspace counts and next actions. No labor-market trend or fabricated personal progress is introduced.
- Pipeline stages remain backed by existing saved-job and application APIs. The whole non-interactive card surface starts a pointer drag; touch uses long-press; keyboard and screen-reader users have an explicit stage menu. Ordinary stage changes use the existing conditional update and optimistic rollback. Saved → Applied asks the candidate to confirm they submitted; Closed requests an actual outcome. No lane ordering is persisted.
- `@dnd-kit/core` provides pointer/touch sensors and drop target handling; `lucide-react` supplies consistent icons. Both dependencies are pinned in the npm manifest and lockfile. We did not add a UI framework, persistence layer, or pipeline ordering model.
- The dashboard hero asset is an original generated illustration (`apps/frontend/public/career-orbit.jpg`), created for this concept with the prompt: “Wide landscape; an editorial 3D orbital radar instrument made of luminous lavender and cyan rings, an iridescent crystal sphere and signal points, against ink-indigo; premium technical product photography; no text, logos, UI or watermark.” It is not a third-party brand asset.

## Actual browser evidence

These captures were taken from the running production build at the stated viewport sizes, with the local synthetic candidate. The short WebM shows an actual card-surface drag and the persisted stage change.

| View | Evidence |
| --- | --- |
| Dashboard, English, desktop light (1440×900) | [Screenshot](screenshots/phase-3-6/checkpoint-a/desktop-en-dashboard-light.png) |
| Dashboard, English, desktop dark (1440×900) | [Screenshot](screenshots/phase-3-6/checkpoint-a/desktop-en-dashboard-dark.png) |
| Dashboard, Hebrew RTL, desktop light (1440×900) | [Screenshot](screenshots/phase-3-6/checkpoint-a/desktop-he-dashboard-light.png) |
| Pipeline board, English, desktop light (1440×900) | [Screenshot](screenshots/phase-3-6/checkpoint-a/desktop-en-pipeline-board-light.png) |
| Pipeline board, Hebrew RTL, desktop light (1440×900) | [Screenshot](screenshots/phase-3-6/checkpoint-a/desktop-he-pipeline-board-light.png) |
| Dashboard, English, mobile light (390×844) | [Screenshot](screenshots/phase-3-6/checkpoint-a/mobile-en-dashboard-light.png) |
| Pipeline board, English, mobile light (390×844) | [Screenshot](screenshots/phase-3-6/checkpoint-a/mobile-en-pipeline-board-light.png) |
| Dashboard, Hebrew RTL, mobile dark (390×844) | [Screenshot](screenshots/phase-3-6/checkpoint-a/mobile-he-dashboard-dark.png) |
| Pipeline board, Hebrew RTL, mobile dark (390×844) | [Screenshot](screenshots/phase-3-6/checkpoint-a/mobile-he-pipeline-board-dark.png) |
| Card-surface drag recording | [WebM](screenshots/phase-3-6/checkpoint-a/video/pipeline-card-drag.webm) |

The original pre-concept browser captures are preserved under `screenshots/phase-3-6/before/`. They document the previous implementation that the product owner rejected; the prior “after” folder is not presented as accepted work.

## Verification

- Backend: `ruff check`, `ruff format --check`, mypy, and PostgreSQL-backed pytest passed. **182 passed** against a disposable PostgreSQL container; one upstream Authlib deprecation warning remains.
- Frontend: production build, Prettier check, strict TypeScript check, ESLint, and component tests passed. **18 component tests passed** across 3 files.
- Full stack: **38 Playwright tests passed** (19 desktop and 19 mobile, 46.4 seconds) using synthetic data and disposable PostgreSQL. This includes pipeline persistence, drag from the card surface, saved-to-applied confirmation, mutation failure recovery, mobile/RTL navigation, and accessibility checks.
- Dependencies: npm audit reported **0 vulnerabilities**; the locked Python dependency audit reported no known vulnerabilities in 47 packages.
- Browser capture: no page or console errors. The capture logged canceled local route navigations while moving between pages; these were not API failures.

This concept preserves the local synthetic boundary and existing authenticated ownership checks. It does not add administrative writes, external identity-provider traffic, ATS collection, or public endpoints. Passing engineering checks does not constitute visual or interaction approval. The application-wide transformation, PR merge, and production use remain blocked on their existing approval gates. Pipeline persistence has no manual ordering within lanes; mobile users may scroll the board horizontally or use the list view and accessible stage menu.
