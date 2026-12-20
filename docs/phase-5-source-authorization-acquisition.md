# Phase 5 source authorization and acquisition review

**Reviewed 20 December 2026.** Checkpoint 5.0.1 engineering is owner-approved.
The remaining constraint is documented source rights. This review changes the
acquisition order and the registry. It creates no board approvals.

## Decision

- **First request: Lendbuzz on Lever Global (`lendbuzz`).** It has an
  employer-branded Tel Aviv careers view, fits the existing adapter, and
  benefits from Lever's explicit published-post collection guidance. Ask the
  employer for narrowly scoped written permission and ask Lever or the
  employer's Lever administrator to confirm applicable restrictions in
  parallel. [Employer careers](https://www.lendbuzz.com/careers) · [Lever board](https://jobs.lever.co/lendbuzz/?location=Tel+Aviv)
- **Parallel fallback: Bluevine Israel (`bluevineisrael`), then Pagaya Israel
  (`pagayais`).** These are smaller, dedicated Greenhouse Israel boards and
  simpler to reconcile than a global Lever board. Use whichever source
  first has complete evidence, a nonempty approved board, and owner approval.
  [Bluevine board](https://job-boards.greenhouse.io/bluevineisrael) · [Pagaya board](https://job-boards.greenhouse.io/pagayais)
- **Second Lever lead: WalkMe (`walkme`).** Keep it in parallel if there is
  a warm introduction. SAP completed its acquisition of WalkMe. Confirm
  who can authorize use of this board and whether its current ATS
  arrangements affect continuity. The corporate approval may take longer,
  which is a planning assumption. [WalkMe careers](https://www.walkme.com/careers/) · [Lever board](https://jobs.lever.co/walkme/?location=Tel+Aviv) · [SAP announcement](https://news.sap.com/2024/09/sap-completes-walkme-acquisition/)
- **Scale through employer opt-in and one vetted feed.** Start partner
  conversations with Ashby and an existing Greenhouse distribution partner
  or mutual employer. Evaluate one negotiated Israel feed as coverage for
  employers those channels miss. [Ashby partner program](https://developers.ashbyhq.com/docs/integration-partners) · [Greenhouse Job Distribution Directory](https://integrations.greenhouse.com/t/job-distribution)

The four candidate employers remain pending authorization. The review used
public documentation and HTML careers material. It did not access an ATS
posting API, execute collection, request credentials, send outreach, or save
real vacancy records. [Updated employer registry](phase-5-0-1-source-readiness.md#ranked-research-registry)

## Lever rights by activity

| Activity | Published evidence and decision |
| --- | --- |
| Public automated reads | Lever's Postings API repository expressly says published jobs “may be scraped by third parties.” Global and EU origins are documented and unpublished postings are excluded. This is affirmative provider evidence for collection of public posts. The documented numeric limit concerns application POSTs. Confirm any GET limits and cadence for this use, respect `Retry-After`, and stop on access denial. [Postings API](https://github.com/lever/postings-api) |
| Temporary storage | The public documentation does not specify a third-party retention period or expressly grant storage in CareerRadar's database. Request temporary local storage of the allowed fields, including sanitized descriptions if the existing harness is used. Agree on the deadline, revocation, and permitted retained evidence. |
| Normalization and indexing | The scraping language does not expressly grant transformation or an independent index. Request permission for private field parsing, title/location normalization, unsafe HTML removal, job-level deduplication, and internal QA. Seek separate scope for translation, rewritten descriptions, persistent public indexing, or secondary use. |
| Display | The docs describe custom careers sites and linking to the hosted application flow. They do not expressly grant an independent aggregator rights to display any employer's text or branding. Ask separately for specific display fields, audience, attribution, and original application links. The pilot asks for in-process readback only. |
| Paid display, downstream reuse and redistribution | No general grant was identified for operating a paid career discovery product with those listings, syndicating them, exposing bulk/API access, or relicensing descriptions and logos. Obtain explicit terms from an authorized rights holder and resolve any applicable ATS restrictions before enabling these uses. |

Lever's separate customer terms address internal use of its services, direct
competitor access, certain competitive benchmarking, distribution of services
and documentation, and customer ownership of customer data. They do not
resolve whether a specific external public-GET pilot requires separate Lever
consent or who can license an employer's posting content. Confirm the
applicable agreement and scope for the exact employer. The GitHub repository
documentation is evidence of the stated public scraping permission. [Lever customer terms, sections 1 and 4](https://www.lever.co/legal/terms-of-service)

Lendbuzz and WalkMe both use Global-host Lever links with a Tel Aviv filter
on their human-facing pages. The existing collector reads the **whole board**
and paginates through an empty page. The authorization must cover all returned
locations and the current normalized fields. Budget two complete snapshots,
including page requests, the terminal empty page, and any authorized retry
allowance. Two snapshots may take more than two GET requests. An Israel-only
or metadata-only grant requires a compatible, separately reviewed source
scope before using the existing harness. [Lever list contract](https://github.com/lever/postings-api#get-a-list-of-job-postings) · [Existing adapter](../apps/backend/careerradar/providers/lever.py)

## Greenhouse and Ashby distribution

### Greenhouse

Bluevine and Pagaya remain candidates for direct, private testing with
employer permission and confirmation of applicable Greenhouse terms. Public
Job Board GET access and the careers integration documentation establish the
interface. They do not settle third-party retention or commercial display.
[Job Board API](https://docs.greenhouse.io/job-board) · [Customer agreement](https://www.greenhouse.com/master-subscription-agreement)

Greenhouse's directory lists employer distribution integrations. **Secret
Tel Aviv** is a relevant Israeli precedent for an employer-configured
connection that sends jobs to its board. **JobMinglr** describes syncing
active jobs and removing closed ones. **JobTarget** and **Broadbean** are
employer-side distribution channels and potential partnership leads.
Greenhouse Job Ad Market is an employer purchasing workflow for selected
ads. None of these listings establishes that CareerRadar can re-ingest
their listings or access all Greenhouse jobs. Ask an existing partner
whether it can authorize a named employer delivery channel and pass through
the rights and lifecycle obligations CareerRadar needs.
[Secret Tel Aviv listing](https://integrations.greenhouse.com/partners/secret-tel-aviv?taxon_id=49)
· [JobMinglr listing](https://integrations.greenhouse.com/partners/jobminglr-free-job-posts)
· [JobTarget listing](https://integrations.greenhouse.com/partners/job-target?taxon_id=41)
· [Broadbean listing](https://integrations.greenhouse.com/partners/broadbean?taxon_id=49)
· [Job Ad Market](https://support.greenhouse.io/hc/en-us/articles/16087957323291-Purchase-a-job-ad-from-a-third-party-job-board)

The general Greenhouse Integration Partner page currently says new
applications are paused. It lists a mutual customer and an active website
with a privacy policy as prerequisites, and describes out-of-cycle reviews
as generally tied to urgent mutual-customer requests. Treat direct program
entry as a later option. Ask about approved delivery via a named customer
or existing partner first. [Integration Partner program](https://www.greenhouse.com/integration-partner)

### Ashby

Ashby's public Job Postings API describes an employer careers-page use.
Its Integration Partners guide explicitly says Ashby does not support
tools aggregating from that API. The guide directs job boards to a
dedicated partner feed or applicable documented API Reference endpoints.
We therefore classify all nine Ashby employers as **partner route only**
for CareerRadar. The existing public adapter and demo are benchmark or
fixture material for this acquisition plan. Employer consent alone does
not resolve Ashby's stated position on the public aggregation path.
[Public API](https://developers.ashbyhq.com/docs/public-job-posting-api)
· [Integration Partners](https://developers.ashbyhq.com/docs/integration-partners)

For the partner feed, Ashby provisions JSON or XML, refreshed hourly.
An employer opts in through Ashby Admin and its published postings enter
the feed. Ask for the partner agreement, test scope, opt-in proof, approved
cadence and geography, attribution, permitted data fields, display and
licensing scope, and instructions for expired posts and withdrawals.
An hourly update schedule describes delivery freshness. It gives no
guarantee of Israeli coverage or authorization of downstream exports.
[Dedicated Partner Job Feeds](https://developers.ashbyhq.com/docs/dedicated-partner-job-feeds)

## Licensed-feed shortlist

The entries below describe published vendor offers, limits, and evidence of
Israel coverage. Provider marketing counts are not verified technical-market
inventory. Every offer still needs a review of the signed terms, actual
Israel technology employer overlap, and which upstream rights pass through.

| Candidate | Israel evidence and usable rights | Procurement decision |
| --- | --- | --- |
| **Techmap JobDataFeeds** | Dedicated `IL` API and bulk-feed product marketed for job board backfill. Its website terms defer purchased feed and API rights to their subscription agreements or a custom contract. [Israel feed](https://jobdatafeeds.com/data/countries/il) · [Terms](https://jobdatafeeds.com/terms) | **First enterprise RFI.** Ask for an employer-only Israel technology slice or allowlist, source rights, licensed public display and normalization, baseline/delta/closure semantics, and terms of use after cancellation. |
| **Jobo** | Country coverage includes Israel. Section 7 explicitly permits storage, normalization, ranking, and display in free or paid products with provenance. Raw redistribution, bulk export and competing data APIs are restricted. It requires at least weekly expiry sync for public listings and a ten-business-day removal window after notice. [Coverage](https://jobo.world/coverage) · [Terms, sections 7, 12 and 14](https://jobo.world/terms) | **Conditional second RFI.** The terms disclaim upstream IP clearance and shift broad indemnity to the customer. Require an authorized-source subset or a written provenance/warranty arrangement and review removal and indemnity terms before commitment. |
| **Job Listings API (MORT)** | Publishes Israel coverage. Standard terms allow caching and attributed display of individual listings, with limits on wholesale republication and dataset resale. Its guide markets aggregated Ashby posts. [Israel coverage](https://joblistingsapi.com/data/countries/il) · [Terms](https://joblistingsapi.com/legal/terms) · [Ashby guide](https://joblistingsapi.com/guides/get-ashby-job-postings-api) | Confirm Ashby-partner or employer provenance for included records or exclude the unverifiable sources. Ask about persistent normalized fields, approved audience, retention, deletion, and end-user API boundaries. |
| **jobdataapi.com** | Describes an Israel-filtered API and job board backfill. The API terms offer access, disclaim ownership of underlying content, and prohibit competing API use. The public aggregate-statistics license excludes job rows. [Israel backfill](https://jobdataapi.com/job-post-data-backfill-for-israel/) · [API terms](https://jobdataapi.com/accounts/pricing/) · [Reuse policy](https://jobdataapi.com/methodology/) | Keep as a coverage benchmark and rights inquiry. Obtain an explicit grant for employer listings and public display before considering use. |
| **Careerjet** | Runs an Israel site and markets a separate licensed global Job Data API. Its free publisher search API is a referral integration and excludes an independent job database or index. [Israel site](https://www.careerjet.co.il/about-us) · [Paid data API](https://www.careerjet.com/recruiter/jobs-data-api) · [Free publisher terms](https://www.careerjet.com/partners/register/as-publisher/terms-and-conditions) | Confirm Israel is included in the paid SKU and request exact rights and coverage. The free publisher terms do not fit CareerRadar ingestion. |
| **Goozali** | Israel technology-specific Jobs API. The API exception permits attributed use within apps and user display, while forbidding resale and republication of all or a large part as another board. [Developer docs](https://goozali.com/developers) · [Terms](https://goozali.com/terms) | Strong local coverage lead for a negotiated, clearly scoped arrangement. The standard plan does not establish the rights needed to backfill CareerRadar at scale. |
| **Lightcast Global** | Official coverage table lists Israel. It sells posting data for labor-market use. [Coverage](https://kb.lightcast.io/en/articles/9368629-available-countries-in-global) · [Global Job Postings API](https://docs.lightcast.io/lightcast-api/reference/overview-global-job-postings) | Keep for aggregate market intelligence or an enterprise quote. Fresh, active Israel job descriptions and candidate-facing display rights need confirmation for the actual SKU. |

Before a trial, ask for a **counts-only** audit against a named set of 100
Israeli technology employers and synthetic schema examples. Require counts
by active status, employer, source and language; source-direct URL and
location precision; publication versus observation time; update and closure
signals; Hebrew and English completeness; and license conditions by upstream
source. Require lineage from an employer or its authorized channel to the
vendor for the permitted use, plus the ability to exclude unverifiable
sources and prove delisting. A downstream vendor license alone leaves
upstream terms unresolved. Arrange any real sample and storage only after
separate approval for that sample.

## Fastest route to one, and scale to 100

1. **One approved employer.** Once outreach is authorized, send the Lendbuzz
   employer note and Lever clarification in parallel. Ask Bluevine through
   an available warm route at the same time, with Pagaya and WalkMe as
   backups. If normalized-description storage or full-board scope is
   declined, ask for an employer-controlled export or a narrower pilot
   proposal and have it reviewed before running anything. Pick the first
   unambiguous written grant. A warm introduction can outweigh the default
   order. [Contact shortlist and first messages](phase-5-source-outreach-contacts.md)
   · [Technical follow-ups](phase-5-source-outreach-templates.md)
2. **One contract check, then a small pilot.** Log the signer, source and
   terms version, permitted uses, fields, request window, cadence, budget,
   retention, and revocation contact. Obtain exact board approval from the
   owner. Run the existing isolated two-snapshot harness and verify
   completeness, stable IDs, lifecycle behavior, and deletion. Ask for
   separate ongoing rights and approval for a 3–5 employer soak before
   enabling scheduled collection. [Pilot gates](phase-5-0-1-source-readiness.md#checkpoint-evidence-and-acceptance-criteria)
3. **Build the repeatable channel before the next adapter.** At 5–10
   authorized employers, reuse a single permission form and onboarding
   checklist for employers that already fit Greenhouse or Lever. In parallel,
   seek one opt-in feed partner relationship. Prefer Ashby's formal route
   when it can deliver target employers and Greenhouse employer/partner
   distribution when available. Use introductions through portfolio
   networks and employer communities to reduce individual onboarding
   work. Keep opt-in and revocation evidence per employer.
4. **Expand coverage across signed channels.** At 25–40 employers, compare
   opt-in feed coverage against the target list and use one licensed Israel
   feed for missing, approved employers. First qualify that feed against
   an approved cohort and the baseline metrics. Add a connector only when
   a signed contract and a sample demonstrate coverage the existing path
   cannot provide. For the 100-employer target count distinct verified
   employer identities that have usable rights, active delivery, and a
   successful freshness check in the agreed window. Track authorized
   employers with zero active vacancies separately. Deduplicate across
   channels and retain lineage so withdrawn sources can be removed.

Track authorization conversion `approved employers / contacted employers`,
median days to written approval, distinct eligible employers with fresh
delivery, and cost per such employer. Compare feed performance on
completeness, freshness, duplicate rate, explicit Israel eligibility,
and closure/takedown reliability. Treat delivery lag and expired records
as procurement criteria before integrating a feed. The procurement,
scheduled pilot, candidate display, commercial redistribution, and
production decisions remain separate.
