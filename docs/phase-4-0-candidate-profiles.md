# Phase 4.0 — CV intelligence and candidate profiles

## Architecture and data model

The local candidate workspace adds **Career profile** in English and Hebrew.
Candidates can enter professional details manually or upload a sample PDF or
DOCX, review the draft, and save it. An import replaces the draft only. A
previously saved profile stays in place until a save succeeds. Discard restores
the saved version. A separate, confirmed delete clears the saved profile.

Alembic revision `0008_candidate_profiles` adds one PostgreSQL table with
`user_id` as its primary key and a cascading foreign key to `users`. `data`
is a JSONB document validated by Pydantic and checked by the frontend Zod
contract. `revision` is a UUID used to detect competing writes. A transaction
locks the owner row and checks the revision before updating or deleting the
profile. A stale edit cannot resurrect a previously deleted profile.

The model stores structured roles with a title and optional employer, start
and end period. `present` records an explicitly current role. Unknown periods
use `null`. The other fields hold bounded lists of evidence for technical
skills, leadership, education, certifications, languages and achievements.
Empty lists represent missing evidence. Professional category and seniority are
separate labels. The application suggests labels from recognized titles using
the existing taxonomy. It does not adopt them automatically. An ambiguous title
or multiple current roles leaves seniority unknown. Preferences stay in their
existing record and describe what the candidate wants, while the career profile
describes what the candidate confirms about their experience.

## API contract

All routes are under `/api/v1/workspace`. The existing opt-in local workspace
gate, loopback origin and database requirements, and server-side session apply
to every operation. Mutations also use the verified browser Origin and API Host.

| Method and path | Request | Success |
| --- | --- | --- |
| GET `/profile` | Session | `200` with `profile`, current `revision` (or null), and `max_upload_bytes` |
| POST `/profile/cv` | Raw `application/pdf` or DOCX media type | `200` with extracted `facts`, separate `suggested` labels, and an `incomplete` flag. No database write. |
| PUT `/profile` | JSON with `revision` and typed `profile`; null revision for creation | `200` with the saved profile and new revision |
| DELETE `/profile` | `X-Profile-Revision` from the last saved profile | `204`; repeated deletion of an absent record is harmless |

`401` means session required, `403` means browser origin or host failed,
and `404` means the workspace is unavailable at that address. `409` means
the profile changed. Import errors return fixed codes for unsupported type,
oversize, malformed or unsafe content, missing text, timeout or parser capacity.
The Next.js route streams mutations to the verified loopback API and sends
private, non-cacheable responses. It forwards no filename or client-supplied
identity.

## Extraction and security review

The implementation uses pypdf for text-based PDFs and Python ZIP inspection
plus defusedxml for DOCX. No LLM is needed for this milestone. Extraction cost
is local CPU and memory. A later semantic approach would require an independent
accuracy comparison, informed consent and a retention review before considering
any transfer off the local machine.

- The API authenticates before reading the request body. It checks both
  declared and streamed byte counts. The default document limit is 2 MiB,
  configurable between 1 KiB and 4 MiB via `CAREERRADAR_CV_MAX_UPLOAD_BYTES`.
  Profile JSON has a separate 128 KiB cap.
- At most two CV uploads are read or parsed concurrently per API process.
  Upload reading and the subprocess each have a five-second deadline. The
  subprocess is killed if it exceeds the deadline. It has a three-second CPU
  limit, no core dumps, and a 384 MiB address-space ceiling on Linux. The
  subprocess inherits no application environment or provider credentials.
- PDFs use strict parsing, bounded cross-reference streams and a 12-page
  limit. Encrypted PDFs, forms, attachment containers and active PDF actions
  are rejected. DOCX members are never extracted to paths. Archive members,
  aggregate expanded bytes, and XML reads are capped. The parser checks the
  Word document type and blocks traversal, encrypted ZIP entries, macros,
  embedded objects, DTD and entity declarations. Neither format renders
  documents or follows external references. Extracted text is capped at
  60,000 characters.
- The original bytes and full text exist in memory during extraction. Only
  extracted fields reach the private browser draft. Unsaved drafts are in
  page state, with no local browser storage. No original file, raw text,
  filename, or temporary profile draft is written to PostgreSQL or disk by
  the application. Confirmed profiles are retained until explicit deletion
  or account deletion. Database deletion clears the live record. PostgreSQL
  backups and WAL require their own retention policy before real-data use.
- Session-derived ownership applies to all SQL. Administrators can only read
  their own profile through these routes. Mutation Origin and Host checks,
  revision conflicts, cross-user identity attempts, and private error/no-store
  behavior are covered by tests. Profile text is rendered as plain editable
  text. Parser stderr is discarded, response errors contain fixed strings
  and SQLAlchemy hides parameters. Automated artifacts use fictional CVs only.

### Limits

The extraction rules recognize English and Hebrew section headings, explicit
role lines and date ranges, plus simple document reading order. The parser
lacks OCR and cannot consistently reconstruct multicolumn PDFs or associate
titles, employers and dates on unrelated lines. A text-based, unfamiliar layout
can yield a partial or empty draft. Candidates can fill those gaps manually.
The small, authored fixtures support engineering verification; the results do
not establish accuracy on real CVs. Chromium supplies the browser evidence.
The subprocess is resource bounded. It is not a general-purpose document
sandbox or malware scanner.

## Synthetic extraction evaluation

The independently authored expected facts and labels are in
[the corpus](../tests/fixtures/cv/corpus.json). Text is rendered into documents
by [the test generator](../tests/cv_fixtures.py). Labels record what each
fictional CV says, including facts the implementation currently misses.

| Measure | Observed |
| --- | --- |
| Readable fixtures processed | 5/5 (one English PDF, English and Hebrew DOCX, mixed-language table DOCX, and an instruction-like text case) |
| Exact extracted fact items | 30/32, with 0 extra items. Each role counts once and must match all its fields. |
| Employment periods with a complete matching role | 6/7 |
| Category suggestions | 5/6 expected labels, with 0 extra labels |
| Seniority suggestions | 2/2 explicit unambiguous cases, with 0 suggestions in the other three |
| Negative document cases | 10/10 fixed diagnostic responses, including invalid format, encrypted file, DOCX archive and XML restrictions and PDF without text |

The sparse CV intentionally uses separate lines for title, employer and dates
and mentions Rust in an unstructured summary. The current parser misses the
role, its resulting category and the Rust skill. The adversarial prose
fixture mentions a doctorate and a CISO title as instructions rather than
profile evidence. Neither value appears in the draft. These are exact counts
on small fixtures, without a claim about production accuracy.

## Local use

Run `uv sync --locked` from the repository root, then `npm ci` and
`npx playwright install chromium` from `apps/frontend`. With Docker running,
execute `sh checks/candidate-stack.sh` from the root to start disposable
PostgreSQL, FastAPI, Next.js and mock sign-in and run the browser suite. The
test uses `http://127.0.0.1:3102/en/career-profile` and the matching Hebrew
route. For local workspace configuration, see [Phase 3.4](phase-3-4-personal-workspace.md).
The sample files are under `tests/fixtures/cv`.

## Verification and screenshots

- **145 backend tests**, including five new PostgreSQL profile cases and the
  Alembic schema check and downgrade/upgrade cycle. One existing Authlib HTTPX
  deprecation warning.
- **16 frontend component and contract tests** and **30 Playwright tests**.
  The browser run includes 14 scenarios against the disposable full stack and
  16 preview/outage scenarios, with zero retries. The two new full-stack cases
  cover both English and Hebrew, file import, explicit suggestion acceptance,
  editing, persistence, draft cancellation and profile deletion.
- Ruff lint and formatting, strict mypy, TypeScript, ESLint, Prettier and the
  production Next.js build passed. The npm audit found zero vulnerabilities.
  The Python dependency audit found no known vulnerabilities or adverse
  statuses across 47 packages.
- The separate security pass reviewed authorization and CSRF propagation,
  cleanup and termination of the subprocess, parser resource caps, private
  response caching, log redaction, and profile deletion and revision behavior.
  No open critical or high findings for the local synthetic scope.

| Draft review | Desktop (1440 × 900) | Mobile (390 × 844) |
| --- | --- | --- |
| English | [Playwright capture](screenshots/phase-4-0/desktop-career-profile-cv-review-en.png) | [Playwright capture](screenshots/phase-4-0/mobile-career-profile-cv-review-en.png) |
| Hebrew | [Playwright capture](screenshots/phase-4-0/desktop-career-profile-cv-review-he.png) | [Playwright capture](screenshots/phase-4-0/mobile-career-profile-cv-review-he.png) |

## Acceptance gates

Phase 4.0 is a local synthetic development milestone. Engineering acceptance
is independent of extraction quality on real documents, search quality, live
source permissions, commercial rights, and production readiness. Phase 4.1
may build and evaluate on candidate-confirmed synthetic profiles once the
engineering merge and post-merge gates pass.
