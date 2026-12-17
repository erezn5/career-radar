# Phase 3.6 · Reference alignment

The original CareerRadar files under `docs 2/design-references/phase-3-6/` are the visual source for this revision. The comparison covers the shell, dashboard and desktop and mobile pipeline, with the other three references reserved for Checkpoint B.

| Owner reference | Running application |
| --- | --- |
| 01 · Candidate dashboard | [1568 × 1003 rendered dashboard](screenshots/phase-3-6/reference-alignment/desktop-dashboard-en-light.png) |
| 02 · Career Pipeline | [1586 × 992 board](screenshots/phase-3-6/reference-alignment/desktop-pipeline-en-light.png) · [Same viewport during a drag](screenshots/phase-3-6/reference-alignment/desktop-pipeline-drag.png) |
| 06 · Mobile Pipeline | [390 × 694 Interview stage](screenshots/phase-3-6/reference-alignment/mobile-pipeline-en-light.png) |

The shell follows the continuous navy sidebar and wide search bar in the references. The dashboard uses the compact gradient banner, fine bordered matching cards, a stage timeline and a separate interview card. The pipeline uses the full-width title band, compact segmented selector and large tinted columns. On phones, the Board/List control sits next to the title, stage navigation centers the selected lane, and the search icon opens the existing pipeline filters. The data comes from the local synthetic fixtures. The interview card shows the recorded application date; matching cards show compatibility scores and confirmed evidence from the existing recommendation endpoint.

Additional captures cover [desktop dark](screenshots/phase-3-6/reference-alignment/desktop-dashboard-en-dark.png), [Hebrew desktop](screenshots/phase-3-6/reference-alignment/desktop-pipeline-he-dark.png), [Hebrew mobile](screenshots/phase-3-6/reference-alignment/mobile-pipeline-he-dark.png), and [Hebrew list view](screenshots/phase-3-6/reference-alignment/mobile-pipeline-list-he-dark.png). The [WebM recording](screenshots/phase-3-6/reference-alignment/pipeline-drag.webm) shows a card lifted from its surface, dropped in Interview, and acknowledged by the running application. The capture confirmed the persisted stage through the existing owner-scoped API and restored the original synthetic stage afterward.

Open the [local preview](http://127.0.0.1:3136/en) and select **Sign in → Continue with Google → Fixture candidate**. See the [Checkpoint A.1 startup instructions](phase-3-6-checkpoint-a1.md#review-the-running-build) to restart the preview. Visual approval remains pending on draft PR #19.

Local verification passed with **18 component tests** and **38 desktop and mobile Playwright scenarios**. TypeScript, ESLint, Prettier and the production build passed. Twelve settled captures across four widths had zero Axe violations and zero page-level horizontal overflow. The tests exercised keyboard search, the centered mobile stage selector, and the existing touch and desktop application moves. [Browser results](screenshots/phase-3-6/reference-alignment/browser-results.json)
