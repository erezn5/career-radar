"""Predeclared acceptance fixture scenarios independent of the regression generator."""

from careerradar.intelligence.evaluation import Evaluation, PostingPair, QueryLabels
from careerradar.intelligence.fixtures import FixtureBoard, FixturePosting, FixtureSet
from careerradar.intelligence.search import SearchFilters

# Jobs and relevance come from authored role and location intent, not retrieval dictionaries.
# Each recipe has a canonical display title, a matched intent, and a second paraphrase.
ROLE_CASES = (
    ("Senior API engineer", "backend developer", "מהנדס תוכנה", "Tel Aviv", 5000),
    ("Analyste en sécurité", "incident response analyst", "אבטחת מידע", "Haifa", 4000),
    ("Test automation specialist", "QA engineer", "בודק תוכנה", "Jerusalem", 3000),
    ("Data Pipeline Developer", "ETL engineer", "הנדסת נתונים", "Ramat Gan", 8600),
    ("Staff Production Reliability Engineer", "SRE", "תשתיות ענן", "Herzliya", 6400),
    ("מעצב ממשק משתמש", "experience designer", "עיצוב ממשק", "Haifa", 4000),
    ("Embedded Firmware Developer", "C++ engineer", "מהנדס קושחה", "Tel Aviv", 5000),
    ("Swift Applications Engineer", "iOS developer", "פיתוח מובייל", "Petah Tikva", 7900),
    ("Product Owner", "product manager", "ניהול מוצר", "Jerusalem", 3000),
    (
        "Principal Applied ML Scientist",
        "machine learning engineer",
        "למידת מכונה",
        "Be'er Sheva",
        9000,
    ),
    ("Frontend Accessibility Developer", "frontend engineer", "מפתחת פרונטאנד", "Haifa", 4000),
    ("Creative Lead", "design lead", "הובלת עיצוב", "Tel Aviv", 5000),
)
PROVIDERS = ("greenhouse", "ashby", "lever")
DOMAINS = ("Astronomy", "Health", "Mobility", "Retail", "Energy", "Education", "Finance", "Music")


def acceptance_fixture() -> tuple[FixtureSet, Evaluation, dict[str, object]]:
    boards = []
    pairs: list[PostingPair] = []
    queries = []
    truth: dict[str, str] = {}
    for index in range(96):
        title, en_intent, he_intent, city, locality = ROLE_CASES[index % len(ROLE_CASES)]
        label = f"accept-{index:03d}"
        employer = f"Synthetic {DOMAINS[index // len(ROLE_CASES)]}"
        keys = {}
        # The first two postings are duplicate publications. The third is an
        # independently staffed vacancy, including when it copies the title exactly.
        actual = {"east": "primary", "west": "primary", "second": "second"}
        for offset, name in enumerate(actual):
            provider = PROVIDERS[(index // 4 + offset) % 3]
            board = f"{label}-{name}"
            key = f"{provider}/{board}/entry"
            keys[name] = key
            truth[key] = f"{label}-{actual[name]}"
            href = f"https://{label}.example/jobs/{actual[name]}"
            namespace: str | None = label
            requisition: str | None = actual[name]
            verified = index % 4 in {0, 2}
            if index % 8 == 1 and name == "second":
                requisition = "primary"  # a real separate vacancy with a corrupted ID
            if index % 8 == 3 and name == "west":
                namespace = None
                requisition = None
            if index % 8 == 5:
                href = f"https://{label}.example/careers"
                verified = False
            if index % 8 == 7 and name == "west":
                requisition = "legacy-loc-42"  # conflicting employer evidence
            status = "closed" if index % 12 == 0 and name == "second" else "active"
            text = (
                f"<p>Scope: {en_intent}. מיקום: {city}.</p>"
                if offset == 0
                else f"<p>Scope: {he_intent}. Work with the {DOMAINS[index // len(ROLE_CASES)]} team.</p>"
            )
            posting = FixturePosting(
                external_id="entry",
                title=title,
                url=href,
                locations=[city],
                description_html=text,
                status=status,
                namespace=namespace,
                requisition=requisition,
                verified_apply_url=verified,
            )
            boards.append(
                FixtureBoard(
                    company=label, name=employer, provider=provider, board=board, postings=[posting]
                )
            )
        pairs.extend(
            (
                PostingPair(left=keys["east"], right=keys["west"], same=True, case="positive"),
                PostingPair(
                    left=keys["east"],
                    right=keys["second"],
                    same=False,
                    case="ambiguous" if index % 8 in {1, 5, 7} else "negative",
                ),
            )
        )
        q = title if index % 5 == 0 else he_intent if index % 3 == 0 else en_intent
        if index % 11 == 4:
            q = "Marine Archaeology"
            judgments: dict[str, int] = {}
        else:
            judgments = {keys["east"]: 3}
            if index % 12 != 0:
                judgments[keys["second"]] = 3
        queries.append(
            QueryLabels(
                q=q,
                relevant=judgments,
                filters=SearchFilters(
                    company=f"fixture-{label}",
                    locality_id=locality if index % 6 else None,
                ),
            )
        )
    return (
        FixtureSet(boards=boards),
        Evaluation(pairs=pairs, queries=queries, truth=truth),
        {
            "companies": 96,
            "postings": len(boards),
            "pairs": len(pairs),
            "queries": len(queries),
            "role_templates": len(ROLE_CASES),
            "labels": "Author-defined vacancy identity, role intent and eligibility",
        },
    )
