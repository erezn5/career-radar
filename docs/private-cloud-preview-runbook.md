# CareerRadar cloud private preview

This runbook targets the existing `erezn5/career-radar` monorepo, Vercel
`career-radar` project, Render `CareerRadar / Private Preview` environment and
Neon PostgreSQL 17 database `careerradar` in Frankfurt. Use the available Free
tiers. Cloud deployment requires draft PR review and an explicit release
decision. Production, live collection, CV uploads and paid resources are outside
this release.

```mermaid
flowchart LR
  Owner[Approved Google account] -->|Vercel Authentication over HTTPS| Vercel[Next.js]
  Vercel -->|Server credential over HTTPS| Render[FastAPI]
  Render -->|Verified TLS, direct endpoint| Neon[(Neon PostgreSQL 17)]
  Owner <-->|Google sign-in| Google[Google OIDC]
```

## Provider configuration

| Item | Render | Vercel |
| --- | --- | --- |
| Project | CareerRadar, Private Preview, service `careerradar-api` | Existing project `career-radar` |
| Git repository | `erezn5/career-radar` | Same repository |
| Branch and release | `main`, manual deploy of verified SHA, service auto-deploy off | `main`, staged build and manual promotion, disable automatic custom-domain assignment |
| Root | Repository root | `apps/frontend` |
| Runtime | Dockerfile, Docker context `.`, Frankfurt, Free | Next.js, Node.js 24, Frankfurt function region where available |
| Build | `docker build -f Dockerfile .` builds Python 3.13 with `uv sync --locked --no-dev` | `npm ci` then `npm run build`, configured in `vercel.json` |
| Start | Docker `CMD` checks the preview opt-in, then runs `uvicorn careerradar.api:app --host 0.0.0.0 --port "$PORT" --no-access-log --no-proxy-headers` | Vercel serves the Next.js build. For a local production build use `npm run start -- --port 3000`. |
| HTTPS | Assigned `https://<service>.onrender.com` for server calls | Existing stable project `https://<project>.vercel.app` for browser calls and OAuth |
| Health | `/ready` for deploy readiness. `/health` for process liveness. | Owner tests the protected URL after a release. |

`render.yaml` captures the settings for a new service. Apply its settings in
the existing Render environment and avoid creating a second service if the
planned service already exists. Free Render can sleep after 15 minutes and
take about a minute to wake. Initial real sign-in after a cold start may need
a retry once readiness returns. Render Free lacks the pre-deploy command used
on paid services, so use the controlled database step below. [Render Free](https://render.com/docs/free),
[Render Blueprint settings](https://render.com/docs/blueprint-spec).

The frontend treats a successful session response with no user as an expired
or invalid session, and treats transport failures, timeouts, and non-success
responses as temporary backend unavailability. On a temporary failure it shows
a bilingual recovery state and checks the public `/ready` endpoint at most 12
times over 60 seconds. Only this idempotent readiness GET is repeated; sign-in,
save, and pipeline writes are never automatically retried. A manual retry
remains available after the bounded checks stop. Failure diagnostics contain
the timestamp, path without query parameters, HTTP status, duration, correlation
ID, and a fixed exception category. They exclude request and response bodies,
headers, cookies, OAuth parameters, and exception messages.

## Render variables

Set the following in Render service settings. The two browser origins must
be identical, without a trailing slash. The frontend URL is the **Vercel**
browser origin even though FastAPI is hosted on Render. Use the
[Render environment template](examples/render-preview.env.example).

| Variable | Value |
| --- | --- |
| `CAREERRADAR_PRIVATE_PREVIEW_ENABLED` | `true` |
| `CAREERRADAR_DATABASE_URL` | `postgresql+psycopg://<runtime-role>:<encoded-password>@<direct-neon-host>/careerradar?sslmode=verify-full&sslrootcert=system&channel_binding=require` |
| `CAREERRADAR_PREVIEW_SERVICE_TOKEN` | High-entropy base64url value, same on both services. Generate with `openssl rand -hex 32` and store directly in secret managers. |
| `CAREERRADAR_PREVIEW_GOOGLE_EMAIL` | Exact Google email approved by the owner, one address only |
| `CAREERRADAR_AUTH_ENABLED` | `true` |
| `CAREERRADAR_AUTH_GOOGLE_CLIENT_ID` | Google Web OAuth client ID |
| `CAREERRADAR_AUTH_GOOGLE_CLIENT_SECRET` | Google Web OAuth client secret |
| `CAREERRADAR_AUTH_FRONTEND_ORIGIN` | `https://<project>.vercel.app` |
| `CAREERRADAR_AUTH_API_ORIGIN` | `https://<project>.vercel.app` |
| `CAREERRADAR_JOB_INTELLIGENCE_ENABLED` | `true` |
| `CAREERRADAR_PERSONAL_WORKSPACE_ENABLED` | `true` |
| `CAREERRADAR_ADMIN_WORKSPACE_ENABLED` | `false` |
| `CAREERRADAR_LIVE_PILOT_ENABLED` | `false` |
| `CAREERRADAR_MATCHING_PREVIEW_ENABLED` | `false` |
| `CAREERRADAR_RECOMMENDATIONS_ENABLED` | `false` |

Leave admin subjects and pilot approvals unset. Use Neon’s direct endpoint,
certificate hostname verification, system trust roots and mandatory channel
binding. Do not pass host overrides or disable TLS. The app needs a dedicated
runtime role with connect and schema usage, SELECT on all application tables,
and INSERT/UPDATE/DELETE on `users`, `user_sessions`, `sign_in_attempts`,
`saved_jobs`, `tracked_applications`, `candidate_preferences` and
`candidate_profiles`. Give it no schema ownership, DDL, or writes to the job
catalog. Set the relevant default grants for new tables through the migration
role after review. [Neon secure connections](https://neon.com/docs/connect/connect-securely).

## Vercel variables

Use Vercel's production environment for the stable, protected project URL.
Use the [Vercel environment template](examples/vercel-preview.env.example).
Enable **All Deployments** Vercel Authentication for the project first. Verify
the project membership and restrict Vercel access to the owner before adding
real secrets. Keep protection bypass and public share links off. Keep automatic
branch deployments off for this project and verify hosting-plan eligibility
and billing before activation. Vercel Hobby is limited to qualifying personal,
non-commercial usage. If this preview or repository integration requires Pro,
stop and confirm the cost with the owner. [Vercel plans](https://vercel.com/pricing).

| Variable | Value |
| --- | --- |
| `CAREERRADAR_PRIVATE_PREVIEW_ENABLED` | `true` |
| `CAREERRADAR_PREVIEW_ORIGIN` | `https://<project>.vercel.app`, exact canonical HTTPS origin |
| `CAREERRADAR_API_BASE_URL` | `https://<service>.onrender.com`, no path or trailing slash |
| `CAREERRADAR_PREVIEW_SERVICE_TOKEN` | Same sensitive token as Render |
| `CAREERRADAR_WORKSPACE_MODE` | `private-preview` |

Omit `CAREERRADAR_ADMIN_MODE`, `CAREERRADAR_MATCHING_PREVIEW_MODE` and
`CAREERRADAR_RECOMMENDATIONS_MODE`. Store only server-side variables. The
frontend cannot fall back to browser-side synthetic fixtures in hosted mode.
Never copy the Neon URL, Google secret or service token into a
`NEXT_PUBLIC_*` variable. [Vercel Deployment Protection](https://vercel.com/docs/deployment-protection),
[Vercel staged promotion](https://vercel.com/docs/deployments/promoting-a-deployment).

## Google OAuth

Register a **Web application** with the exact redirect URI
`https://<project>.vercel.app/api/v1/auth/callback`, after the owner confirms
the stable Vercel alias and Google account. Use Google's Testing audience and
verify the requirements for the authorized domain in the Console. If Google
rejects the Vercel alias for this client, stop and resolve the domain with the
owner. The server uses Authlib, PKCE, one-time state and nonce, signed Google
ID-token validation, and the verified email allowlist. The database continues
to identify the user by issuer and subject. The scope is `openid profile email`.
Google Testing may admit anyone using these scopes, so the app also checks
the email and `email_verified` before it creates a session. Session cookies
are Secure, HttpOnly, SameSite=Lax, and limited to the host. Changing the
approved address invalidates old preview sessions.
[Google web OAuth](https://developers.google.com/identity/protocols/oauth2/web-server),
[Google Testing behavior](https://support.google.com/cloud/answer/15549945).

## Initial release procedure

1. After review, validate backend and frontend CI on the exact release SHA.
   Use a clean checkout of that SHA for the commands below. There are no
   hosted settings, identities, or secrets in GitHub Actions.
2. Verify Neon project and branch ownership. Use the preview database only.
   Check the Free restore window and create a restore point if supported.
   Run the following locally as the release operator with
   `CAREERRADAR_DATABASE_URL` injected from a secret store. Use the direct
   Neon **migration role** URI in the same TLS format as the runtime URI.
   Keep that credential out of Render.

   ```sh
   uv sync --locked --no-dev
   uv run --locked --no-dev python -m checks.prepare_private_preview
   ```

   The release command validates the database, takes the existing projection
   lock, then runs Alembic and the idempotent fixture seed in one transaction.
   It stops on non-fixture registry data. Grant the runtime role its table
   permissions after initial migration. Keep `/ready` at 503 until its schema
   matches the application. A failed release command blocks deployment.
3. Deploy the reviewed SHA to Render manually and wait for `/ready`. Use an
   unauthenticated request to verify private endpoints, OpenAPI and the CV
   route deny access even with a spoofed origin header. Only `/health` and
   `/ready` are public, and they return a status without operational data.
4. From the reviewed frontend checkout, link only the existing project with
   `vercel link`, then use `vercel deploy --prod --skip-domain` after approval.
   Vercel Git auto-deploy is disabled in `vercel.json`. Verify the generated and stable hostnames
   require Vercel authentication. Promote to the stable alias only with the
   approved account's access in place. Complete real Google sign-in in a
   normal browser. Check the bilingual synthetic banner, CV upload absence,
   direct-API denial, indexing headers, and a saved vacancy and pipeline move
   across a refresh and a Render restart. Verify logged-out and unauthorized
   identities cannot reach job or workspace data.
5. Check both providers' logs without copying callback parameters, cookies,
   tokens, or private profile fields. Record the release SHAs, stable URL,
   recovery point and smoke results. Do not configure a custom domain unless
   the owner requests that separately.

## Operations and rollback

- **Monitoring.** Use Render health status and service logs, Vercel function
  errors, and Neon usage and restore history. Smoke the protected browser URL
  after releases. Expect cold starts. Use the free limits and billing alerts
  where supported and avoid automated keepalive pings, paid add-ons or backup
  services. Verify actual Free-plan limits in provider dashboards before sharing.
- **Backup.** Use Neon's Free restore history and record its available point
  before migrations. Rehearse a non-destructive restore to a temporary branch
  only if the free project quota permits it. A longer retention, portable backup,
  or availability commitment requires a separate decision. Verify fixtures and
  persisted workspace records on the restored branch before any cutover.
- **Application rollback.** Reassign the Vercel alias to the last verified build.
  Use Render's rollback for a retained deployment or redeploy the exact previous
  SHA. Check the target against the current Neon schema before switching.
  The project currently expects an exact Alembic head. For future schema changes,
  rehearse previous and new app behavior against the new schema and plan a
  maintenance window when the prior app would fail readiness.
- **Database rollback.** Recover to a separate Neon branch first. Validate
  readiness, fixture counts and private data before switching connections.
  Require owner approval for replacing or deleting data. Disposable CI covers
  migration round trips. Actual hosted recovery and rollback are release checks.

[Neon restore](https://neon.com/docs/introduction/branch-restore),
[Render rollback](https://render.com/docs/rollbacks).
