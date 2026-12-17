# Phase 3.6 · Checkpoint A.1

The owner’s six reference images set the visual direction. A.1 implements the shell, dashboard, and desktop and mobile pipeline from references 01, 02, and 06. References 03–05 still guide the later Job Explorer, Recommendations, and Admin work.

The shell has a navy rail, filled indigo selection, real job search, and mobile shortcuts that respect the existing feature flags. The dashboard uses a compact blue-to-violet banner, a two-column desktop layout, and counts and next actions derived from the existing candidate workspace. Shared color, type, spacing, elevation, and focus tokens support light and dark themes. Company marks and badge styles use the same system across the dashboard and board.

The mobile board shows a readable lane with a preview of its neighbor. All five shortcut buttons fit at 320 px and scroll to their respective stages in English and Hebrew. The existing list view and filters remain available. Desktop and touch dragging reuse dnd-kit. The overlay, lane highlighting, and insertion placeholder show the current destination. Horizontal scrolling uses the board’s physical edges to work in both text directions. The existing server action still handles conditional updates and rollback. Saved → Applied still requires submission confirmation, and Closed still requires an outcome. [dnd-kit drag overlay documentation](https://dndkit.com/legacy/api-documentation/draggable/drag-overlay/)

## Review the running build

Use the [local dashboard](http://127.0.0.1:3136/en) or [pipeline](http://127.0.0.1:3136/en/pipeline). Sign in through **Continue with Google → Fixture candidate** to see seeded workspace records. To restart the disposable preview, run `CAREERRADAR_PREVIEW_PORT=3136 CAREERRADAR_TEST_API_PORT=8196 POSTGRES_PORT=55476 sh checks/local-preview.sh` from the root with Node 24, uv, and Docker available. The launcher uses the loopback mock identity provider and a disposable PostgreSQL database.

| Live capture | Evidence |
| --- | --- |
| Desktop dashboard · English light and dark | [Light](screenshots/phase-3-6/checkpoint-a1/desktop-dashboard-en-light.png) · [Dark](screenshots/phase-3-6/checkpoint-a1/desktop-dashboard-en-dark.png) |
| Desktop pipeline · English board and list, Hebrew dark board | [Board](screenshots/phase-3-6/checkpoint-a1/desktop-pipeline-en-light.png) · [List](screenshots/phase-3-6/checkpoint-a1/desktop-pipeline-list-en-light.png) · [Hebrew](screenshots/phase-3-6/checkpoint-a1/desktop-pipeline-he-dark.png) |
| Phone dashboard · English light and Hebrew dark | [English](screenshots/phase-3-6/checkpoint-a1/mobile-dashboard-en-light.png) · [Hebrew](screenshots/phase-3-6/checkpoint-a1/mobile-dashboard-he-dark.png) |
| Phone pipeline · English light and Hebrew dark | [English](screenshots/phase-3-6/checkpoint-a1/mobile-pipeline-en-light.png) · [Hebrew](screenshots/phase-3-6/checkpoint-a1/mobile-pipeline-he-dark.png) · [List](screenshots/phase-3-6/checkpoint-a1/mobile-pipeline-list-he-dark.png) |
| Tablet and narrow phone Hebrew layouts | [820 px](screenshots/phase-3-6/checkpoint-a1/tablet-pipeline-he-light.png) · [320 px](screenshots/phase-3-6/checkpoint-a1/compact-pipeline-he-dark.png) |
| Applied → Interview whole-card move | [Drag frame](screenshots/phase-3-6/checkpoint-a1/desktop-pipeline-drag.png) · [WebM](screenshots/phase-3-6/checkpoint-a1/pipeline-drag.webm) |

At the comparison viewports, the desktop dashboard hero went from 359 px to 223 px tall. The desktop board now starts at 302 px, down from 394 px. At 390 px wide, a phone lane grew from 179 px to 289 px, and the board starts at 273 px instead of 506 px. The local comparison gallery pairs references 01, 02, and 06 with the corresponding live screenshots.

## Engineering evidence

- **182 backend tests passed** against disposable PostgreSQL, including migrations. Ruff, formatting and strict mypy passed. One upstream Authlib deprecation warning remains.
- **18 frontend component tests passed.** ESLint, TypeScript, Prettier, and the Next.js production build passed.
- **38 Playwright scenarios passed in 45.2 seconds** across desktop and mobile. Coverage includes both scroll directions, touch movement, optimistic rollback after conflicting changes, confirmation, session ownership, feature flags, and board/list persistence. The recorded move persisted to PostgreSQL and the fixture was restored afterward.
- **12 settled browser states had zero Axe violations and zero page-level horizontal overflow.** The shell and move menu were checked with keyboard interactions. All 42 light and dark palette pairs met the tested contrast thresholds. The lowest text ratio was **5.25:1** and the lowest focus indicator ratio was **5.58:1**. The evidence covers the checkpoint’s browser states and token pairs. A full cross-browser and assistive-technology conformance audit remains open. [Contrast and viewport evidence](screenshots/phase-3-6/checkpoint-a1/contrast-and-layout.json) · [WCAG contrast guidance](https://www.w3.org/WAI/WCAG22/Understanding/contrast-minimum.html)
- npm found zero vulnerabilities. The locked Python audit found no known vulnerabilities or adverse statuses in 47 packages.

The implementation uses the existing session, owner-scoped mutation, and CSRF checks. Feature flags and the local synthetic-data boundary remain in force. Checkpoint A.1 is ready for visual review in draft PR #19. Checkpoint B starts after A.1 approval. Merge requires final visual and interaction approval.
