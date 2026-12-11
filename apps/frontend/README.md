# CareerRadar frontend foundation

Run locally with Node 24.

```sh
cd apps/frontend
npm ci
npm run dev
```

The App Router search workspace listens on `127.0.0.1:3000`. It starts with synthetic fixtures and supports search, filters, ordering, and pagination. Fixture search matches text locally. The Python preview is responsible for ranking in API mode.

To use the local FastAPI preview, load the repository's synthetic intelligence fixture and run FastAPI with `CAREERRADAR_JOB_INTELLIGENCE_ENABLED=true`. Start Next.js with `CAREERRADAR_API_BASE_URL=http://127.0.0.1:8000 npm run dev`. The server calls `GET /api/v1/intelligence/jobs`. The preview accepts a loopback origin and surfaces API failures to the user.

```sh
npm run typecheck
npm run build
```
