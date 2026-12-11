# Phase 3.1.1 full-stack CI stabilization

## Findings

The reviewed commit was `c5cc5ea7d0137a5e37a6c42b3719852a7f47119c`. The [original push failure](https://github.com/erezn5/career-radar/actions/runs/48742640627/job/149838391697) identified the mobile **Next page** click, where a job card received the pointer. The [original PR failure](https://github.com/erezn5/career-radar/actions/runs/48742794736/job/149838901729) additionally found temporary ambiguity in the unscoped detail text locator. Both subsequent runs timed out in the mobile scenario. Those logs did not identify the last action before timeout.

Four original desktop and four original mobile executions passed on macOS. The same 8 executions passed in the Ubuntu x64 Playwright 1.66 container with its bundled Node 26. The remote runner uses Node 24. A baseline mobile trace still recorded a job-card hit during the pagination action before the action succeeded. The focused browser probe measured a 390 px layout viewport and scrollable widths of 432 px for English and 395 px for Hebrew. English snapshots identified the header side group, language link, and navigation extending outside the layout viewport. The header's grid track and non-wrapping backend status enforced their minimum-content widths. This caused the document width used by Chromium's mobile coordinate mapping to differ from the visual viewport width. The test had been comparing scroll width to the expanded `innerWidth`.

The job rows and pagination are normal-flow siblings. The measured overflow came from the responsive masthead in `apps/frontend/app/styles.css`. The captured browser resource responses succeeded, with no browser exceptions or hydration errors during the probe. The baseline detail snapshots and mutation samples showed one visible description in the settled detail view. The earlier PR log saw another exact match outside the detail region during navigation. The app retains its one detail panel and existing Suspense boundaries.

## Changes and verification

- Allow the mobile masthead track (`apps/frontend/app/styles.css`) to shrink and the status text to wrap. Keep the language button and marker at their intrinsic widths.
- In `apps/frontend/tests/candidate.spec.ts`, wait for the selected posting URL, assert the correct heading and text inside the accessible detail panel, and independently require exactly one visible copy of the description. Verify both cursor navigation and document width against `documentElement.clientWidth` and the configured viewport. The test keeps native pointer actionability, with zero retries and the original test timeout.
- In `.github/workflows/frontend.yml` and `apps/frontend/playwright.config.ts`, retain failure traces, screenshots, error contexts, and the HTML report. Upload logs from FastAPI and Next.js after redaction. CI uploads only the synthetic test reports, browser evidence, and sanitized service logs. It neither collects an environment dump nor includes local credential files.
- Local corrective checks passed 4/4 full-stack tests with one worker, 20/20 consecutive mobile repetitions with one worker in 28.0 seconds, and 14/14 complete browser tests with two workers in 8.5 seconds. The existing full-stack projects cover English search/details and Hebrew filtered retrieval. Nine component and contract tests and 93 backend tests passed before synchronization with `main`.

## Repository reconciliation

| Phase | Commits and history | Inclusion and dependencies |
| --- | --- | --- |
| 0, 1, and 1.1 | `096c3ac`, `6404819` | Repository foundation, ATS adapters, and synthetic acceptance are ancestors of `main`. Live-source approval remains separate. |
| 1.2 and 2.1 | `434ea55`, `5c5c03f`, `e4f6708`, `01840b1`, [#1](https://github.com/erezn5/career-radar/pull/1) | Included in `main` through `b573fbd`, with acceptance documentation, migrations, and evaluation evidence. |
| 2.2 | `2320e3c`, `189e642`, [#2](https://github.com/erezn5/career-radar/pull/2), isolated draft [#4](https://github.com/erezn5/career-radar/pull/4) | The integration tree's non-frontend files match `189e642`. Included in `main` through [#7](https://github.com/erezn5/career-radar/pull/7) at `7904f1f`. False-split and relevance targets remain open. |
| 3.0 | `02473a9`, [#3](https://github.com/erezn5/career-radar/pull/3), isolated draft [#5](https://github.com/erezn5/career-radar/pull/5) | `apps/frontend` in the integration tree exactly matches `02473a9`. Included through [#7](https://github.com/erezn5/career-radar/pull/7). |
| 3.1 and 3.1.1 | `c5cc5ea` and the corrective work on `feat/phase-3-1-candidate-experience`, [#6](https://github.com/erezn5/career-radar/pull/6) | Included through [#8](https://github.com/erezn5/career-radar/pull/8) at `383808e`. Draft #6 retains the stabilization history. |

The pre-merge tree for #7 matched `14e89a71d93f5489e17de9fe76bbcd98555088cb`. Local and [PR CI](https://github.com/erezn5/career-radar/actions/runs/48747706725) passed 96 backend tests. PostgreSQL migration checks passed, including upgrade, downgrade, and metadata validation. The exact Phase 3.0 frontend tree built and passed desktop and mobile search, pagination, and empty-state checks against the synthetic FastAPI stack. Its npm audit found zero vulnerabilities. The integration path preserves the documentation, offline evaluation archive, and migrations from both phases.


## Remote acceptance and trunk verification

The [validated trunk PR](https://github.com/erezn5/career-radar/pull/8) matched the locally tested tree `52fa6af2fe92cbf3ce04060a8e9eb66889a2a105`. Its branch, the original stabilization draft, and the trunk PR each passed 97 backend tests, 9 component and contract tests, 10 standalone Playwright tests, and all 4 full-stack scenarios on their first attempts. The npm and backend dependency audits reported no known vulnerabilities. The same tests ran on `main` after the merge. [Post-merge Backend CI](https://github.com/erezn5/career-radar/actions/runs/48755674368) · [Post-merge Frontend CI](https://github.com/erezn5/career-radar/actions/runs/48755674534)

[Deliberate failure workflow](https://github.com/erezn5/career-radar/actions/runs/48754332841) restored the reviewed commit's CSS on a diagnostic branch. Both mobile stack tests failed their viewport-width assertions as expected. The downloaded full-stack artifact contained two traces, two failure screenshots, two error contexts, the HTML report, and the sanitized FastAPI and three Next.js server logs. The diagnostic branch stayed outside the integration path.
