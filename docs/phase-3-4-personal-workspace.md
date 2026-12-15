# Phase 3.4 personal career workspace

The workspace adds saved jobs, a manual application list, and optional job preferences. Guests can use the explorer. A guest who chooses Save or Track returns from sign-in to the selected posting or application form. The candidate confirms the action there.

## Data and identity

- `saved_jobs` and `tracked_applications` use a primary key of internal user UUID plus stable source posting UUID. They store personal information and a job reference. Vacancy title, employer and availability come from existing job and projection records.
- The first save retains its source posting. Saving the same posting or a current member of its canonical group reuses the existing save. A PostgreSQL user row lock serializes saves for one user. The shared projection lock keeps membership stable during the write. A later split leaves the bookmark on its original posting. If distinct saved postings later merge, the Saved Jobs view preserves both bookmarks, which can be removed individually. Unsave in search or details removes the current group's bookmarks for that user.
- Closed vacancies stay in the workspace with a closed label. Loss of the posting or projection yields an unavailable label. The stable reference survives even when the job cannot be resolved. Existing applications remain editable.
- Applications are entered manually from a vacancy. The list filters by Applied, Interview, Offer, Rejected or Withdrawn. It stores a date and optional plain-text notes. Opening an external posting or saving a vacancy creates no application.
- `candidate_preferences` is one row per user. Titles preserve their display text and are deduplicated using the existing normalizer. Categories and seniority use the search taxonomy. Locations use the existing Israeli locality IDs. Remote and hybrid are optional. Browsing and search work independently of preferences.

## API and security review

All routes use the `/api/v1/workspace` prefix.

| Operation | Method and path |
| --- | --- |
| List saves or look up saves for search results | `GET /saved`, with optional `posting_id` and `offset` |
| Save or remove | `PUT /saved/{posting_id}` and `DELETE /saved/{posting_id}`. Delete accepts optional `opportunity=true` for the current canonical group. |
| List applications | `GET /applications`, with optional `status` and `offset` |
| Create or edit an application | `POST /applications/{posting_id}` and `PUT /applications/{posting_id}` |
| Read or replace preferences | `GET /preferences` and `PUT /preferences` |

The review checked that the API derives the owner from Phase 3.3's valid session. Every personal query and mutation uses that UUID. Administrators use the same ownership rules as candidates. The backend requires an exact configured Origin and Host for changes. Next.js forwards the actual browser Origin and the session cookie through its server actions. Sign-in destinations use a route allowlist and an optional validated UUID.

The workspace defaults to disabled. It requires opt-in on both applications, enabled authentication and the synthetic job preview, loopback auth origins and PostgreSQL, and a direct loopback request. Vacancy reads are limited to synthetic sources. Personal API responses use `no-store` and `no-referrer`. Next.js personal reads bypass the shared fetch cache. Validation failures use a generic response, and access logs omit personal workspace paths. Notes render as text. Test fixtures use fictional identities and notes. Browser tests use the local mock identity provider and block DNS resolution outside the loopback hosts. The backend mock intercepts provider token and signing-key requests in memory.

## Migration and scope

Migration `0007_workspace` adds the three personal tables and expands the existing sign-in destination field for the safe vacancy return path. It does not backfill or change existing job data. Downgrading removes personal records and discards outstanding sign-in attempts for routes the previous version cannot handle. Verify downgrades only against disposable data.

The workspace applies only to the local synthetic preview. Preferences are stored for later use. There is no automatic application submission or status detection.

## Acceptance evidence

- 124 backend tests passed against disposable PostgreSQL, including eight workspace cases and four migration cases. The Phase 3.3 schema round trip preserved existing users and sessions and retained outstanding attempts for compatible routes.
- 13 frontend component and contract tests passed. Ruff, strict mypy, TypeScript, ESLint, Prettier and the production build passed.
- 24 Playwright scenarios passed on desktop and mobile with zero retries. Twelve used PostgreSQL, FastAPI and the loopback OIDC mock. The suite covers the guest return path, save and unsave from search and details, manual application changes, filtering, preference persistence, English and Hebrew, accessibility and a backend outage.
- The Python audit found no known vulnerabilities or adverse project statuses across 45 locked packages. npm audit found zero vulnerabilities. Authlib still emits the previously documented HTTPX adapter deprecation warning.
- The separate code and security review found no unresolved critical or high findings. GitHub still reports no branch protection or repository rulesets on main. Repository settings were left as found.

[Desktop saved jobs](screenshots/phase-3-4/desktop-workspace-saved-en.png) · [Desktop applications](screenshots/phase-3-4/desktop-workspace-applications-en.png) · [Mobile Hebrew preferences](screenshots/phase-3-4/mobile-workspace-preferences-he.png)
