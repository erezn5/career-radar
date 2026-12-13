# Phase 3.3 authentication and authorization

## Decision

Use Google OpenID Connect with Authlib's Starlette integration. FastAPI exchanges the authorization code, validates the ID token, looks up the internal user and issues the session. Next.js reads the same session through FastAPI. Auth.js would put session ownership in Next.js and require FastAPI to validate a second credential or depend on a second session interface. A hosted identity broker would add account setup and an external service for a single provider.

References: [Authlib Starlette integration](https://docs.authlib.org/en/v1.5.0/client/starlette.html), [Google OIDC](https://developers.google.com/identity/openid-connect/openid-connect), [Auth.js session strategies](https://authjs.dev/guides/extending-the-session), and [OAuth 2.0 security best current practice](https://www.rfc-editor.org/rfc/rfc9700.html).

## Request flow and trust boundaries

1. Guests can use the dashboard and job explorer. The account link only appears when the local backend reports that sign-in is enabled.
2. A browser POST starts sign-in. FastAPI checks the exact configured frontend Origin and the configured API Host. Authlib builds the Google authorization URL with S256 PKCE and an OIDC nonce. A ten-minute, one-use attempt is bound to a random browser cookie and state. PostgreSQL stores the attempt so consuming it atomically works across workers.
3. The callback consumes the matching attempt before exchanging the code. Authlib validates the RS256 signature, issuer, audience, expiry and nonce. FastAPI also checks the authorized party if present. Provider error content stays on the server and is discarded. The return destination is constructed from an allowed locale and either the profile or operations route.
4. The verified Google issuer and subject identify the internal UUID. The profile stores that UUID and the display name. OAuth tokens and email addresses are not persisted. Inserting the same issuer and subject again preserves the UUID.
5. The random session token is only in the browser. PostgreSQL stores its SHA-256 digest and absolute expiry. FastAPI looks up the current account on each protected request. Reauthentication rotates the session and revokes the previous token. A same-origin-checked POST signs out by deleting the current session and clearing both cookies.
6. Admin authority comes from the server's configured Google subject list. Google profile claims, user input, headers and arbitrary user IDs cannot grant it. Next.js forwards only the session cookie for account and operations reads. FastAPI independently requires a valid administrator session, explicit local admin enablement, a loopback PostgreSQL connection, a direct loopback requester and no forwarding headers. Queries stay scoped to synthetic sources.

The frontend and browser-facing API origins must use the same scheme and hostname. Cookies are host-only, HttpOnly, SameSite=Lax and use Path=/. HTTPS uses Secure cookies with a `__Host-` prefix. Plain HTTP is accepted for literal loopback addresses during development. Use an isolated host for the frontend and API. Cookies are shared across ports on that host. Auth and operations API responses carry `Cache-Control: no-store` and `Referrer-Policy: no-referrer`. The supported server entry points omit OAuth callback query strings from access logs.

## Configuration

Authentication defaults to disabled. The mock integration is available through `sh checks/candidate-stack.sh`, using disposable PostgreSQL, a loopback browser-facing identity page, and in-memory token and JWKS responses. It requires no Google account.

External setup requires owner approval. For a later approved private integration, configure `CAREERRADAR_AUTH_ENABLED`, `CAREERRADAR_AUTH_GOOGLE_CLIENT_ID`, `CAREERRADAR_AUTH_GOOGLE_CLIENT_SECRET`, `CAREERRADAR_AUTH_FRONTEND_ORIGIN` and `CAREERRADAR_AUTH_API_ORIGIN` through ignored local configuration or environment secrets. The registered Google callback URI is the exact API origin plus `/api/v1/auth/callback`. Match the frontend's `CAREERRADAR_API_BASE_URL` to the loopback API origin. Configure administrators using the exact verified Google subjects in the server-only JSON array `CAREERRADAR_AUTH_ADMIN_SUBJECTS`. Update that list and restart the API to apply role changes to existing sessions. Keep admin enablement separate.

## API

| Route | Contract |
| --- | --- |
| `GET /api/v1/auth/session` | Returns `enabled` and the current `user` or null. The user has a UUID, display name and role. |
| `POST /api/v1/auth/sign-in` | Starts sign-in for `locale=en\|he` and `destination=profile\|admin`. Redirects to the provider. |
| `GET /api/v1/auth/callback` | Consumes the OIDC attempt and redirects to a localized profile, operations page or generic failure state. |
| `POST /api/v1/auth/sign-out` | Revokes the session and redirects to the localized dashboard. |
| `GET /api/v1/admin/*` | Existing contracts. Returns 404 outside the local admin boundary, 401 without a session and 403 for a candidate. |

## Security review and limits

The review checked the issuer and subject mapping, key and audience validation, callback state and PKCE binding, exact Origin checks, opaque cookie rotation, expiry and logout, query and header spoofing, direct admin API access, and profile isolation. Migration `0006_auth` adds only identity, session and sign-in attempt tables. A downgrade drops those tables and their records. Preserve them before any rollback involving real accounts.

The Google client and consent screen remain unconfigured. Browser acceptance exercises the mocked issuer and checks English, Hebrew, desktop and mobile. The first Playwright attempt incorrectly sent dummy authorization requests to Google when interception did not catch a browser redirect. Google rejected the dummy client. The final fixture uses a loopback authorization page to prevent this. Authlib currently emits an upstream deprecation warning for its HTTPX compatibility adapter. The locked adapter passed local verification. Google live acceptance, production authentication, commercial and live-data gates remain separate. GitHub returned HTTP 404 for main branch protection and zero repository rulesets in Phase 3.3. The autonomous merge checks remain procedural. Repository protection settings were left as found.


## Local acceptance evidence

- 115 backend tests passed against disposable PostgreSQL, including 16 authentication cases and three migration tests. Alembic validated model consistency and upgrade and downgrade behavior.
- 11 frontend component and contract tests passed. TypeScript, ESLint, Prettier, the production build, Ruff and strict mypy passed.
- 20 Playwright scenarios passed with zero retries across desktop and mobile, including 10 scenarios using PostgreSQL and FastAPI. Chromium verified guest browsing, sign-in, session-backed account navigation, sign-out, candidate access denial, administrator access, localization and accessibility.
- The Python audit found no known vulnerabilities or adverse project statuses across 45 packages. npm reported zero vulnerabilities.

[Desktop English sign-in](screenshots/phase-3-3/desktop-sign-in-en.png) · [Mobile Hebrew sign-in](screenshots/phase-3-3/mobile-sign-in-he.png) · [Mobile Hebrew account](screenshots/phase-3-3/mobile-account-he.png)
