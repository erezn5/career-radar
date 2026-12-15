"""Deterministic English and Hebrew normalization for synthetic job intelligence."""

import re
import unicodedata
from dataclasses import dataclass
from enum import StrEnum
from html.parser import HTMLParser

RULE_VERSION = "2"
# Israel CBS locality codes, 2022 table, e_print.pdf page 51.
LOCALITY_VERSION = "cbs-2022"
LOCALITIES = {
    3000: ("Jerusalem", "ירושלים", "Yerushalayim"),
    4000: ("Haifa", "חיפה", "Hefa"),
    5000: ("Tel Aviv-Yafo", "Tel Aviv", "תל אביב", "תל אביב יפו"),
    6400: ("Herzliya", "הרצליה", "Herzliyya"),
    7900: ("Petah Tikva", "פתח תקווה", "פתח תקוה", "Petah Tiqwa"),
    8600: ("Ramat Gan", "רמת גן"),
    8700: ("Ra'anana", "רעננה", "Raanana"),
    9000: ("Be'er Sheva", "באר שבע", "Beer Sheva", "Beersheba"),
}
SKILLS = re.compile(r"(?<!\w)(c\+\+|c#|\.net)(?!\w)", re.IGNORECASE)
SKILL_TOKENS = {"c++": "cpp", "c#": "csharp", ".net": "dotnet"}
HEBREW_MARKS = re.compile("[\u0591-\u05bd\u05bf\u05c1\u05c2\u05c4\u05c5\u05c7]")
HEBREW = re.compile("[א-ת]")
ENGLISH = re.compile("[a-z]")
LOCALITY_SEPARATORS = re.compile(r"\s*[,;|/]\s*")
LOCALITY_PUNCTUATION = re.compile(r"[-־\u2013\u2014'\u2019\s]+")
TITLE_ALIASES = (
    (
        r"\b(?:software (?:engineer|developer)|(?:מהנדס|מהנדסת|מפתח|מפתחת) תוכנה)\b",
        "software engineer developer מהנדס מהנדסת מפתח מפתחת תוכנה",
    ),
    (r"\b(?:backend|back end|back-end|בקאנד)\b", "backend back end בקאנד"),
    (r"\b(?:frontend|front end|front-end|פרונטאנד)\b", "frontend front end פרונטאנד"),
    (
        r"\b(?:data engineer|data engineering|(?:מהנדס|מהנדסת) נתונים)\b",
        "data engineer engineering מהנדס מהנדסת נתונים",
    ),
)


class Seniority(StrEnum):
    INTERN = "intern"
    JUNIOR = "junior"
    MID = "mid"
    SENIOR = "senior"
    STAFF = "staff"
    PRINCIPAL = "principal"
    MANAGER = "manager"
    DIRECTOR = "director"
    EXECUTIVE = "executive"


class Category(StrEnum):
    SOFTWARE = "software"
    DATA = "data"
    INFRASTRUCTURE = "infrastructure"
    SECURITY = "security"
    PRODUCT = "product"
    DESIGN = "design"
    QUALITY = "quality"


class Arrangement(StrEnum):
    REMOTE = "remote"
    HYBRID = "hybrid"
    ONSITE = "onsite"


LEVELS = {
    Seniority.INTERN: r"intern(?:ship)?|מתמח(?:ה|ים)",
    Seniority.JUNIOR: r"junior|jr|entry level|ג'וניור",
    Seniority.MID: r"mid(?: level)?|intermediate",
    Seniority.SENIOR: r"senior|sr|בכיר(?:ה)?",
    Seniority.STAFF: r"staff(?: engineer| developer)?",
    Seniority.PRINCIPAL: r"principal",
    Seniority.MANAGER: r"manager|מנהל(?:ת)?",
    Seniority.DIRECTOR: r"director|דירקטור(?:ית)?",
    Seniority.EXECUTIVE: r"vp|cto|ciso|chief (?:technology|product|information) officer|סמנכ[״\"]ל",
}
CATEGORIES = {
    Category.SECURITY: r"security|cyber(?:security)?|appsec|סייבר|אבטחת מידע",
    Category.DATA: r"data (?:scientist|science|engineer|engineering|analyst|analytics)|machine learning|נתונים",
    Category.INFRASTRUCTURE: r"devops|sre|infrastructure|platform engineer|תשתיות",
    Category.QUALITY: r"quality assurance|qa|test engineer|בדיקות תוכנה",
    Category.PRODUCT: r"product (?:manager|owner|management)|ניהול מוצר|מנהל(?:ת)? מוצר",
    Category.DESIGN: r"designer|ux|ui design|design (?:lead|manager|director)|product design|מעצב(?:ת)?",
    Category.SOFTWARE: r"software|developer|backend|frontend|full stack|full-stack|תוכנה|בקאנד|פרונטאנד",
}
ARRANGEMENTS = {
    Arrangement.REMOTE: r"remote|מרחוק",
    Arrangement.HYBRID: r"hybrid|היברידי(?:ת)?",
    Arrangement.ONSITE: r"on-site|onsite|on site|במשרד",
}


class TextParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.pieces: list[str] = []

    def handle_data(self, data: str) -> None:
        self.pieces.append(data)


def plain_text(html: str) -> str:
    parser = TextParser()
    parser.feed(html)
    parser.close()
    return " ".join(parser.pieces)


def matching_text(value: str) -> str:
    value = unicodedata.normalize("NFKC", value).casefold()
    value = HEBREW_MARKS.sub("", value).replace("\u05f3", "'").replace("\u2019", "'")
    value = "".join(char for char in value if unicodedata.category(char) != "Cf")
    return " ".join(SKILLS.sub(lambda match: SKILL_TOKENS[match[0]], value).split())


def locality_key(value: str) -> str:
    return LOCALITY_PUNCTUATION.sub("", matching_text(value))


LOCALITY_ALIASES = {
    locality_key(alias): code for code, aliases in LOCALITIES.items() for alias in aliases
}
COUNTRY = re.compile(r"(?<!\w)(?:israel|il|ישראל)(?!\w)")
REMOTE_ISRAEL = re.compile(r"(?:remote|מרחוק)\s*[-־,: (]\s*(?:israel|il|ישראל)\)?")


def find_terms[Kind: StrEnum](patterns: dict[Kind, str], value: str) -> dict[Kind, str]:
    matches: dict[Kind, str] = {}
    for kind, expression in patterns.items():
        match = re.search(rf"(?<!\w)(?:{expression})(?!\w)", value)
        if match:
            matches[kind] = match[0]
    return matches


@dataclass(frozen=True, slots=True)
class JobSignals:
    title: str
    aliases: str
    language: str
    locality_ids: tuple[int, ...]
    country: str | None
    eligible_remote_country: str | None
    arrangement: Arrangement | None
    seniority: Seniority | None
    management_track: bool | None
    categories: tuple[Category, ...]
    evidence: dict[str, object]


def classify(title: str, locations: list[str], description: str) -> JobSignals:
    title_key = matching_text(title)
    body = matching_text(description)
    categories = find_terms(CATEGORIES, title_key)
    if not categories:
        categories = find_terms(CATEGORIES, body)
    levels = find_terms(LEVELS, title_key)
    if not levels:
        # Restrict description inference to explicit metadata, not unrelated mentions.
        level_line = re.search(
            r"(?:seniority|experience level|רמת ניסיון)\s*:\s*([^.;]{1,50})", body
        )
        if level_line:
            levels = find_terms(LEVELS, level_line[1])
    level = next(iter(levels)) if len(levels) == 1 else None
    locality_matches = {
        LOCALITY_ALIASES[key]: part.strip()
        for location in locations
        for part in LOCALITY_SEPARATORS.split(location)
        if (key := locality_key(part)) in LOCALITY_ALIASES
    }
    location_text = matching_text(" | ".join(locations))
    arrangements = find_terms(ARRANGEMENTS, location_text)
    arrangement = next(iter(arrangements)) if len(arrangements) == 1 else None
    country = "IL" if locality_matches or COUNTRY.search(location_text) else None
    eligible_remote_country = (
        "IL"
        if arrangement is Arrangement.REMOTE
        and any(REMOTE_ISRAEL.fullmatch(matching_text(location)) for location in locations)
        else None
    )
    aliases = " ".join(alias for pattern, alias in TITLE_ALIASES if re.search(pattern, title_key))
    language = (
        "mixed"
        if HEBREW.search(title_key) and ENGLISH.search(title_key)
        else "hebrew"
        if HEBREW.search(title_key)
        else "english"
        if ENGLISH.search(title_key)
        else "unknown"
    )
    return JobSignals(
        title_key,
        aliases,
        language,
        tuple(sorted(locality_matches)),
        country,
        eligible_remote_country,
        arrangement,
        level,
        None
        if level is None
        else level in {Seniority.MANAGER, Seniority.DIRECTOR, Seniority.EXECUTIVE},
        tuple(categories),
        {
            "rule_version": RULE_VERSION,
            "locality_version": LOCALITY_VERSION,
            "localities": {str(code): value for code, value in locality_matches.items()},
            "categories": categories,
            "seniority": levels,
            "work_arrangement": arrangements,
        },
    )
