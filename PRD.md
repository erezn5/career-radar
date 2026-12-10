# Product requirements

CareerRadar discovers job openings from company-controlled career sources, initially for the Israeli high-tech market. Operators register approved sources, run collection manually or on a schedule, and use run outcomes to identify stale or unreliable feeds. A read API lets clients browse and filter discovered postings and link to the original source.

The first milestone requires real Greenhouse postings from a verified, explicitly permitted board to survive two collections in PostgreSQL with stable IDs and no duplicate jobs, and to be retrievable through the API. Deterministic verification also covers updates, reopening, concurrent runs, partial responses, and anomaly-safe closure. Lever and Ashby extend the same collection contract. Comeet remains an investigation until access and intended use are confirmed.

Measure each run with a source ID, completeness, outcome, observed count, and diagnostic codes. Preserve the lifecycle of each public posting. Never infer closure from an unreliable snapshot.

AI matching, subscriptions, mobile applications, advanced UI, and public deployment are outside this phase.
