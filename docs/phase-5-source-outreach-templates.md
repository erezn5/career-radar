# CareerRadar source outreach drafts

These drafts are for owner review. Send only after explicit approval of the
recipient and message. Fill in all bracketed scope details before sending.
Use an official employer, provider, or commercial contact channel. Keep
responses and supporting agreements in private records. Store only an opaque
reference in the application.

## 1. Employer — narrow private contract check

**Suggested first recipients** — Lendbuzz Talent Acquisition or its Lever
administrator, and Bluevine Israel Talent Acquisition or its Greenhouse
administrator. Use the same text for WalkMe or Pagaya and confirm the
signing entity and current ATS owner.

**Subject: Permission to test [Employer]'s public careers feed**

Hi [name/team],

I'm working on CareerRadar, a job discovery product focused on Israeli
technology roles. We’d like your written permission for a one-time,
private integration check using [provider, region, exact board key, and
official careers URL] between [UTC start] and [UTC end].

We propose two read-only snapshots of published jobs via the official
GET interface. The snapshots would be at least [interval] apart and use
at most [requests per second] and [total GET requests] including pages
and retries. The current integration reads the entire board. We would
temporarily store its normalized posting IDs, titles, locations, original
links, publication and observation times where available, and sanitized
descriptions in an isolated local database for internal QA and
duplicate checks. Would you approve that scope, including posts outside
Israel if the board returns them?

The check would be private and read-only. We would delete the temporary
data and derived job records by [UTC deletion deadline], keeping only
aggregate technical results if you approve. There would be no applications,
applicant data, publication, scheduled collection, or commercial reuse.

If you can approve the scope, please confirm your role, the exact permitted
board and data fields, any ATS terms or limits that apply, and whom to
contact for changes or withdrawal. If a different team or your ATS provider
must approve this, could you direct us to them?

Thanks,

[Name], CareerRadar

**Hebrew alternative for the employer**

**נושא: בקשת אישור לבדיקה פרטית של לוח המשרות של [שם החברה]**

שלום [שם/צוות],

אנחנו מפתחים את CareerRadar לגילוי משרות טכנולוגיה בישראל. נשמח לאישור
בכתב לבדוק את הלוח [ספק, אזור, מזהה הלוח וקישור רשמי] בין [תחילת החלון ב־UTC]
ל־[סיום החלון ב־UTC].

הבדיקה כוללת שתי קריאות תמונת מצב באמצעות ממשק ה־GET הרשמי, בהפרש של לפחות
[מרווח], עד [קצב] בקשות לשנייה ובסך הכול עד [תקציב בקשות] כולל דפדוף
וניסיונות חוזרים. הממשק מחזיר את הלוח כולו, כולל משרות מחוץ לישראל אם הן
מופיעות בו. נשמור זמנית במסד נתונים מקומי ומבודד את מזהי המשרות, התפקידים,
המיקומים, הקישורים המקוריים, התאריכים הזמינים והתיאורים לאחר הסרת HTML לא
בטוח, לצורך בדיקת תקינות, נרמול ומניעת כפילויות.

נמחק את נתוני המשרות עד [מועד מחיקה ב־UTC]. נשמור רק סיכום טכני מצטבר אם
תאשרו זאת. הבדיקה אינה כוללת פרסום, שימוש מסחרי, איסוף מתוזמן, שליחת מועמדות
או גישה לנתוני מועמדים.

האם תוכלו לאשר את ההיקף, לפרט מגבלות רלוונטיות, ולציין למי לפנות לשינוי או
לביטול האישור? אם נדרש אישור נוסף מספק מערכת הגיוס, נשמח להפניה.

תודה,

[שם], CareerRadar

## 2. ATS provider — permission and partner route

**Subject: CareerRadar — approved route for Israeli employer job discovery**

Hi [provider partnerships/support team],

CareerRadar is planning a small job discovery pilot for Israeli technology
roles. Candidates would apply on the original employer site. We’re looking
for the documented route for employers to share selected published postings
with CareerRadar.

[Insert the relevant provider paragraph below.]

For a private contract check, can you confirm whether two read-only
snapshots from [exact board, region, agreed request window] and temporary
local storage, normalization, sanitized description handling, and
internal API readback are permitted with written employer authorization?
If provider approval or an agreement is also required, please point us
to the applicable process and terms. We won’t test until the scope is
confirmed.

For a later opt-in integration, please share the applicable requirements
for delivery and employer opt-in, eligible fields, retention and
delisting, supported cadence and rate limits, attribution, and candidate
display in a free or paid service. We are requesting an end-user display
option with links to the employer. Any downstream API, export, or
redistribution would require separate written rights.

Thanks,

[Name], CareerRadar

**Provider-specific paragraphs**

- **Lever:** “We found the public Postings API documentation permitting
  third-party scraping of published posts. Does your published guidance
  cover this read scope for [Lendbuzz/WalkMe and their exact board], and can
  the employer grant the requested storage and processing rights? Please
  confirm applicable GET limits and whether an employer-directed XML feed or
  partner arrangement is available for ongoing opted-in distribution.”
- **Greenhouse:** “We’re evaluating [Bluevine Israel/Pagaya Israel] for
  employer-directed testing. Does the employer's written approval suffice
  for this use of the public Job Board API under the applicable terms?
  We saw the pause on partner applications. If a mutual customer wants to
  proceed, is there an approved existing distribution partner or other
  employer-enabled channel suitable for job discovery in Israel?”
- **Ashby:** Use the [partner intake route](https://developers.ashbyhq.com/docs/integration-partners).
  Replace the private-check paragraph with: “We understand your public Job
  Postings API does not support third-party aggregation. We are asking about
  a dedicated employer opt-in partner feed or another API route you approve.
  Can we review the partner agreement and a synthetic schema sample, and learn
  how your feed signals withdrawal, delisting, and eligibility for Israel?”

## 3. Licensed feed or existing distribution partner — due diligence

**Subject: Israel technology job feed — coverage and license inquiry**

Hi [team],

We are evaluating a feed for CareerRadar, a consumer job discovery product
for Israeli technology roles. Could you share your proposed terms,
synthetic schema examples, and aggregate coverage figures for [proposed
list of employers]? Please send counts and documentation for this
initial review. We will arrange any sample of actual vacancies separately
after the permitted scope is approved.

We need employer/ATS provenance and original application URLs, active
versus expired markers, approximate update and removal lag, bilingual
field coverage, and the ability to exclude sources without suitable
rights. Can you identify whether your records come from employer-authorized
feeds, ATS partner feeds, public extraction, or onward vendors, and
describe the rights that pass through for each source category?

Please confirm the terms for internal persistence, normalization,
deduplication, refresh and suppression, and candidate-facing display
in a free or paid service. Please also share attribution, retention after
termination, removal deadlines, backup handling, API or bulk distribution
limits, and any restrictions on combining the feed with direct employer
data. If available, please include commercial terms for a small pilot
and a later 100-employer roster.

Thanks,

[Name], CareerRadar
