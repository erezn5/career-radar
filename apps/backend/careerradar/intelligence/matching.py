"""Deterministic, source-referenced compatibility for confirmed synthetic profiles."""

import re
from dataclasses import dataclass
from datetime import date
from fractions import Fraction
from hashlib import sha256
from html.parser import HTMLParser
from typing import Literal

from pydantic import BaseModel, Field

from careerradar.candidate_profile import ProfileData, Role
from careerradar.config import MatchingWeights
from careerradar.intelligence.normalization import (
    ARRANGEMENTS,
    Arrangement,
    Seniority,
    classify,
    matching_text,
)
from careerradar.workspace import Preferences

ALGORITHM_VERSION = "1"
CALIBRATION_VERSION = "2"
MAX_DESCRIPTION = 24_000
MAX_REQUIREMENTS = 24

Kind = Literal[
    "skill",
    "role",
    "seniority",
    "experience",
    "leadership",
    "availability",
    "location_preference",
    "arrangement_preference",
    "title_preference",
    "category_preference",
    "seniority_preference",
    "unclear",
]
Scope = Literal["required", "preferred", "context"]
Status = Literal["match", "mismatch", "unknown", "uncertain"]

SKILL_ALIASES = {
    "python": ("python", "פייתון"),
    "postgresql": ("postgresql", "postgres", "פוסטגרס"),
    "cpp": ("c++", "cpp", "\u05e1\u05d9 פלוס פלוס"),
    "csharp": ("c#", "csharp", "\u05e1\u05d9 שארפ"),
    "dotnet": (".net", "dotnet", "דוט נט"),
    "sql": ("sql", "אס קיו אל"),
    "airflow": ("airflow", "apache airflow"),
    "kubernetes": ("kubernetes", "k8s", "קוברנטיס"),
    "docker": ("docker", "דוקר"),
    "terraform": ("terraform", "טרפורם"),
    "redis": ("redis", "רדיס"),
    "linux": ("linux", "לינוקס"),
    "java": ("java", "ג'אווה"),
    "javascript": ("javascript", "ג'אווהסקריפט", "js"),
    "typescript": ("typescript", "טייפסקריפט", "ts"),
    "react": ("react", "react.js", "ריאקט"),
    "playwright": ("playwright",),
    "siem": ("siem",),
    "power_bi": ("power bi", "powerbi"),
    "figma": ("figma", "פיגמה"),
    "go": ("go", "golang"),
    "rust": ("rust",),
    "aws": ("aws",),
}
SKILLS = {matching_text(alias): key for key, aliases in SKILL_ALIASES.items() for alias in aliases}
ROLE_PATTERNS = {
    "backend": r"back[ -]?end|בקאנד|צד שרת",
    "frontend": r"front[ -]?end|פרונטאנד|צד לקוח",
    "data_engineering": r"data engineer(?:ing)?|(?:מהנדס(?:ת)?|הנדסת) נתונים",
    "data_analysis": r"data analy(?:st|sis|tics)|אנליסט(?:ית)? נתונים",
    "infrastructure": r"platform engineer(?:ing)?|devops|sre|infrastructure|תשתיות",
    "security": r"security|cyber(?:security)?|appsec|סייבר|אבטחת מידע",
    "qa": r"quality assurance|qa|test engineer|בדיקות תוכנה",
    "product": r"product (?:manager|management|owner)|מנהל(?:ת)? מוצר|ניהול מוצר",
    "design": r"(?:product )?design(?:er)?|ux|ui designer|מעצב(?:ת)?",
    "software": r"software (?:engineer|developer)|(?:מהנדס(?:ת)?|מפתח(?:ת)?) תוכנה",
}
# Functional relationships only earn credit when the posting's skills corroborate them.
RELATED_FAMILIES = frozenset(
    frozenset(pair)
    for pair in (
        ("backend", "infrastructure"),
        ("backend", "qa"),
        ("frontend", "qa"),
        ("data_engineering", "data_analysis"),
        ("infrastructure", "security"),
        ("product", "data_analysis"),
    )
)
IC_LEVELS = [
    Seniority.INTERN,
    Seniority.JUNIOR,
    Seniority.MID,
    Seniority.SENIOR,
    Seniority.STAFF,
    Seniority.PRINCIPAL,
]
REQUIREMENT_HEADERS: dict[str, tuple[Kind, Scope]] = {
    "required skills": ("skill", "required"),
    "כישורי חובה": ("skill", "required"),
    "preferred skills": ("skill", "preferred"),
    "כישורים מועדפים": ("skill", "preferred"),
    "required experience": ("experience", "required"),
    "ניסיון חובה": ("experience", "required"),
    "preferred experience": ("experience", "preferred"),
    "ניסיון מועדף": ("experience", "preferred"),
    "required leadership": ("leadership", "required"),
    "ניסיון ניהולי חובה": ("leadership", "required"),
    "preferred leadership": ("leadership", "preferred"),
    "ניסיון ניהולי מועדף": ("leadership", "preferred"),
    "required arrangement": ("availability", "required"),
    "מתכונת חובה": ("availability", "required"),
}
REQUIREMENT_HINT = re.compile(
    r"^(?:required\b|preferred\b|requirements?\b|qualifications?\b|must\b|"
    r"essential\b|nice to have\b|דרישות|חובה|יתרון)"
)
YEARS = re.compile(r"([1-9]|[12][0-9]|30)\s*(?:year(?:s)?|שנ(?:ה|ים)|שנות)")
LEADERSHIP = re.compile(
    r"people management|team management|managed (?:a |the )?team(?: of \w+)?|"
    r"led (?:a |the )?team(?: of \w+)?|ניהול צוות(?: של \w+)?|ניהלתי צוות"
)


class Evidence(BaseModel):
    kind: Kind
    scope: Scope
    status: Status
    value: str | None = None
    references: list[str] = Field(default_factory=list)


class MatchResult(BaseModel):
    version: str
    state: Literal["scored", "insufficient_evidence", "mandatory_mismatch"]
    score: int | None
    evidence: list[Evidence]


@dataclass(frozen=True, slots=True)
class Calibration:
    """Named switches reproduce development ablations. They are not user settings."""

    precise: bool = False
    evidence_ties: bool = False
    adjacent_roles: bool = False
    transfer_cap: bool = False
    conservative_unknown: bool = False


CALIBRATED_POLICY = Calibration(
    evidence_ties=True,
    adjacent_roles=True,
    transfer_cap=True,
    conservative_unknown=True,
)


@dataclass(frozen=True, slots=True)
class MatchAssessment:
    result: MatchResult
    internal_score: Fraction | None
    direct_role: bool

    def rank_key(
        self, posting_key: str, policy: Calibration
    ) -> tuple[Fraction, Fraction, int, int, str]:
        if self.result.score is None or self.internal_score is None:
            raise ValueError("An unscored match cannot enter the ranking")
        score = self.internal_score if policy.precise else Fraction(self.result.score, 100)
        if not policy.evidence_ties:
            return -score, Fraction(), 0, 0, posting_key
        mandatory = [item for item in self.result.evidence if item.scope == "required"]
        coverage = (
            Fraction(sum(item.status == "match" for item in mandatory), len(mandatory))
            if mandatory
            else Fraction()
        )
        qualifications = sum(
            item.status == "match" and item.kind in {"skill", "experience", "leadership"}
            for item in self.result.evidence
        )
        return -score, -coverage, -qualifications, -int(self.direct_role), posting_key


@dataclass(frozen=True, slots=True)
class Vacancy:
    title: str
    locations: list[str]
    description_html: str


@dataclass(frozen=True, slots=True)
class Requirement:
    kind: Kind
    scope: Scope
    value: str | None
    reference: str


@dataclass(frozen=True, slots=True)
class Signal:
    evidence: Evidence
    strength: Fraction = Fraction(1, 2)


def signal(
    kind: Kind,
    scope: Scope,
    status: Status,
    references: list[str],
    value: str | None = None,
    *,
    partial: bool = False,
) -> Signal:
    strength = (
        Fraction(2, 3)
        if partial
        else Fraction(1)
        if status == "match"
        else Fraction(0)
        if status == "mismatch"
        else Fraction(1, 2)
    )
    return Signal(
        Evidence(kind=kind, scope=scope, status=status, value=value, references=references),
        strength,
    )


class DescriptionBlocks(HTMLParser):
    """Preserve paragraph evidence boundaries without rendering any markup."""

    block_tags = frozenset({"p", "li", "br", "div", "h1", "h2", "h3", "h4", "td", "tr"})
    ignored_tags = frozenset({"script", "style", "template", "iframe", "object"})

    def __init__(self) -> None:
        super().__init__()
        self.blocks: list[str] = []
        self.parts: list[str] = []
        self.ignored = 0

    def flush(self) -> None:
        text = "".join(self.parts).strip()
        if text:
            self.blocks.append(text)
        self.parts.clear()

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in self.ignored_tags:
            self.ignored += 1
        if not self.ignored and tag in self.block_tags:
            self.flush()

    def handle_endtag(self, tag: str) -> None:
        if tag in self.ignored_tags and self.ignored:
            self.ignored -= 1
        if not self.ignored and tag in self.block_tags:
            self.flush()

    def handle_data(self, data: str) -> None:
        if not self.ignored:
            self.parts.append(data)


def role_family(title: str) -> str | None:
    key = matching_text(title)
    specific = [
        family
        for family, pattern in ROLE_PATTERNS.items()
        if family != "software" and re.search(rf"(?<!\w)(?:{pattern})(?!\w)", key)
    ]
    if specific:
        return specific[0] if len(specific) == 1 else None
    return "software" if re.search(ROLE_PATTERNS["software"], key) else None


def requirements(description: str) -> tuple[list[Requirement], str | None]:
    parser = DescriptionBlocks()
    parser.feed(description[:MAX_DESCRIPTION])
    parser.close()
    truncated = len(description) > MAX_DESCRIPTION
    if not truncated and not parser.ignored:
        parser.flush()
    extracted: list[Requirement] = []
    area: str | None = None
    for index, block in enumerate(parser.blocks, start=1):
        ref = f"posting.description.{index}"
        heading, colon, body = matching_text(block).partition(":")
        body = body.strip()
        if heading in {"functional area", "תחום פעילות"} and colon:
            area = role_family(body)
            continue
        definition = REQUIREMENT_HEADERS.get(heading) if colon else None
        if definition is None:
            if REQUIREMENT_HINT.search(heading):
                scope: Scope = (
                    "preferred"
                    if heading.startswith(("preferred", "nice to have", "יתרון"))
                    else "required"
                )
                extracted.append(Requirement("unclear", scope, None, ref))
        else:
            kind, scope = definition
            values: list[str | None] = []
            if kind == "skill":
                aliases = [SKILLS.get(word.strip()) for word in re.split(r"[,;]", body)]
                if all(aliases) and len(aliases) <= 10:
                    values.extend(dict.fromkeys(aliases))
            elif kind == "experience" and (years := YEARS.fullmatch(body)):
                values.append(years[1])
            elif kind == "leadership" and LEADERSHIP.fullmatch(body):
                values.append(None)
            elif kind == "availability":
                values.extend(
                    arrangement.value
                    for arrangement, pattern in ARRANGEMENTS.items()
                    if re.fullmatch(pattern, body)
                )
            extracted.extend(
                [Requirement(kind, scope, value, ref) for value in values]
                or [Requirement("unclear", scope, None, ref)]
            )
        if len(extracted) >= MAX_REQUIREMENTS:
            truncated = True
            break
    # Conflicting mandatory availability statements are ambiguous, not independent blockers.
    modes = {item.value for item in extracted if item.kind == "availability"}
    if truncated or len(modes) > 1:
        extracted = [
            Requirement("unclear", item.scope, None, item.reference)
            if item.kind == "availability"
            else item
            for item in extracted
        ]
    required = {(item.kind, item.value) for item in extracted if item.scope == "required"}
    unique: dict[tuple[Kind, Scope, str | None, str], Requirement] = {}
    for item in extracted:
        if (
            item.scope == "preferred"
            and item.kind != "unclear"
            and (item.kind, item.value) in required
        ):
            continue
        # Repeated wording adds no scoring weight. Keep distinct ambiguous source lines.
        key = (item.kind, item.scope, item.value, item.reference if item.kind == "unclear" else "")
        unique.setdefault(key, item)
    extracted = list(unique.values())
    if truncated or not any(item.scope == "required" for item in extracted):
        extracted.append(Requirement("unclear", "required", None, "posting.requirements"))
    if len(extracted) > MAX_REQUIREMENTS:
        return [*extracted[: MAX_REQUIREMENTS - 1], extracted[-1]], area
    return extracted, area


def confirmed_months(roles: list[Role], as_of: date, eligible: list[str]) -> tuple[int, list[str]]:
    current = as_of.year * 12 + as_of.month - 1
    months: set[int] = set()
    references: list[str] = []
    for index, role in enumerate(roles):
        reference = f"profile.roles.{index}"
        if reference not in eligible or not role.start or not role.end:
            continue
        start_year, _, start_month = role.start.partition("-")
        # Start from the first definitely complete month.
        start = int(start_year) * 12 + (int(start_month) if start_month else 12)
        if role.end == "present":
            end = current
        else:
            end_year, _, end_month = role.end.partition("-")
            end = min(current, int(end_year) * 12 + int(end_month or "1") - 1)
        if end > start:
            months.update(range(start, end))
            references.append(reference)
    return len(months), references


def requirement_signals(
    items: list[Requirement],
    profile: ProfileData,
    matching_roles: list[str],
    as_of: date,
) -> list[Signal]:
    skills: dict[str, str] = {}
    for index, skill in enumerate(profile.skills):
        if key := SKILLS.get(matching_text(skill)):
            skills.setdefault(key, f"profile.skills.{index}")
    leadership = [
        f"profile.leadership.{index}"
        for index, entry in enumerate(profile.leadership)
        if LEADERSHIP.fullmatch(matching_text(entry))
    ]
    months, date_evidence = confirmed_months(profile.roles, as_of, matching_roles)
    results: list[Signal] = []
    for item in items:
        refs = [item.reference]
        status: Status = "unknown"
        if item.kind == "unclear":
            status = "uncertain"
        elif item.kind == "skill" and item.value in skills:
            status = "match"
            refs.append(skills[item.value])
        elif item.kind == "experience" and item.value and months >= 12 * int(item.value):
            status = "match"
            refs.extend(date_evidence)
        elif item.kind == "leadership" and leadership:
            status = "match"
            refs.extend(leadership)
        elif item.kind == "availability" and item.value:
            if available := profile.work_availability.get(Arrangement(item.value)):
                status = "match" if available == "available" else "mismatch"
                refs.append(f"profile.work_availability.{item.value}")
        results.append(signal(item.kind, item.scope, status, refs, item.value))
    return results


def assess_match(
    profile: ProfileData,
    preferences: Preferences,
    job: Vacancy,
    *,
    as_of: date,
    weights: MatchingWeights,
    policy: Calibration,
) -> MatchAssessment:
    items, declared_area = requirements(job.description_html)
    job_taxonomy = classify(job.title, job.locations, "")
    if job_taxonomy.arrangement:
        items = [
            Requirement("unclear", item.scope, None, item.reference)
            if item.kind == "availability" and item.value != job_taxonomy.arrangement
            else item
            for item in items
        ]
    family = role_family(job.title)
    if declared_area and family in {None, "software"}:
        family = declared_area
    family_ref = (
        "posting.description" if declared_area and family == declared_area else "posting.title"
    )
    role_map = {
        f"profile.roles.{index}": role_family(role.title)
        for index, role in enumerate(profile.roles)
    }
    exact = [
        ref for ref, candidate_family in role_map.items() if family and candidate_family == family
    ]
    known = [ref for ref, candidate_family in role_map.items() if candidate_family]
    categories = set(job_taxonomy.categories)
    candidate_categories = set(profile.labels.categories)
    criteria = requirement_signals(items, profile, exact, as_of)
    required_skills = [
        item.evidence
        for item in criteria
        if item.evidence.kind == "skill" and item.evidence.scope == "required"
    ]
    supported_skills = [item for item in required_skills if item.status == "match"]
    related = [
        ref
        for ref, candidate_family in role_map.items()
        if family and candidate_family and frozenset((family, candidate_family)) in RELATED_FAMILIES
    ]
    if exact:
        role = signal("role", "context", "match", [family_ref, *exact])
    elif (
        policy.adjacent_roles
        and related
        and supported_skills
        and len(supported_skills) * 2 >= len(required_skills)
    ):
        skill_refs = [ref for item in supported_skills for ref in item.references]
        role = signal(
            "role",
            "context",
            "match",
            list(dict.fromkeys([family_ref, *related, *skill_refs])),
            "related_role",
            partial=True,
        )
    elif (
        family
        and family != "software"
        and any(item and item != "software" for item in role_map.values())
    ):
        role = signal("role", "context", "mismatch", [family_ref, *known])
    elif categories & candidate_categories:
        role = signal(
            "role", "context", "match", [family_ref, "profile.labels.categories"], partial=True
        )
    else:
        role = signal("role", "context", "unknown", [family_ref])

    groups: dict[str, list[Signal]] = {"role": [role]}
    for kind, group in (
        ("skill", "skills"),
        ("experience", "experience"),
        ("leadership", "leadership"),
    ):
        requested = [result for result in criteria if result.evidence.kind == kind]
        if requested:
            groups[group] = requested
    seniority = profile.labels.seniority
    level = job_taxonomy.seniority
    if level:
        seniority_refs = ["posting.title"]
        if seniority:
            seniority_refs.append("profile.labels.seniority")
        nearby = bool(
            seniority is not None
            and seniority in IC_LEVELS
            and level in IC_LEVELS
            and abs(IC_LEVELS.index(seniority) - IC_LEVELS.index(level)) == 1
        )
        groups["seniority"] = [
            signal(
                "seniority",
                "context",
                "match" if seniority == level or nearby else "mismatch" if seniority else "unknown",
                seniority_refs,
                partial=nearby,
            )
        ]

    def compare(
        kind: Kind,
        has_choice: bool,
        known_value: bool,
        matches: bool,
        field: str,
        source: str,
    ) -> None:
        if has_choice:
            state: Status = ("match" if matches else "mismatch") if known_value else "unknown"
            groups.setdefault("preferences", []).append(
                signal(kind, "preferred", state, [f"preferences.{field}", f"posting.{source}"])
            )

    title_choices = {role_family(title) for title in preferences.titles} - {None}
    compare(
        "title_preference",
        bool(preferences.titles),
        bool(family and title_choices),
        family in title_choices,
        "titles",
        "title",
    )
    compare(
        "category_preference",
        bool(preferences.categories),
        bool(categories),
        bool(categories.intersection(preferences.categories)),
        "categories",
        "title",
    )
    compare(
        "seniority_preference",
        bool(preferences.seniority),
        level is not None,
        level in preferences.seniority,
        "seniority",
        "title",
    )
    compare(
        "location_preference",
        bool(preferences.locality_ids),
        bool(job_taxonomy.locality_ids),
        bool(set(preferences.locality_ids).intersection(job_taxonomy.locality_ids)),
        "locality_ids",
        "locations",
    )
    compare(
        "arrangement_preference",
        bool(preferences.arrangements),
        job_taxonomy.arrangement is not None,
        job_taxonomy.arrangement in preferences.arrangements,
        "arrangements",
        "locations",
    )

    config = weights.model_dump_json().encode()
    if policy == Calibration():
        algorithm = ALGORITHM_VERSION
    elif policy == CALIBRATED_POLICY:
        algorithm = CALIBRATION_VERSION
    else:
        algorithm = f"{CALIBRATION_VERSION}-ablation"
    version = f"{algorithm}+{sha256(config).hexdigest()[:12]}"
    evidence = [item.evidence for item in criteria] + [role.evidence]
    evidence.extend(
        item.evidence for key in ("seniority", "preferences") for item in groups.get(key, [])
    )
    if any(item.scope == "required" and item.status == "mismatch" for item in evidence):
        return MatchAssessment(
            MatchResult(version=version, state="mandatory_mismatch", score=None, evidence=evidence),
            None,
            bool(exact),
        )

    observed = [
        values
        for name, values in groups.items()
        if name != "preferences"
        and any(item.evidence.status in {"match", "mismatch"} for item in values)
    ]
    if len(observed) < 2:
        return MatchAssessment(
            MatchResult(
                version=version, state="insufficient_evidence", score=None, evidence=evidence
            ),
            None,
            bool(exact),
        )

    def mean(name: str, values: list[Signal]) -> Fraction:
        units = [
            (
                Fraction(1, 4)
                if policy.conservative_unknown
                and name != "preferences"
                and item.evidence.status == "unknown"
                else item.strength,
                2 if item.evidence.scope == "required" else 1,
            )
            for item in values
        ]
        return sum((value * weight for value, weight in units), Fraction()) / sum(
            weight for _, weight in units
        )

    configured = weights.model_dump()
    active = [(mean(name, values), configured[name]) for name, values in groups.items()]
    fraction = sum((value * weight for value, weight in active), Fraction()) / sum(
        weight for _, weight in active
    )
    unresolved = any(
        item.scope == "required" and item.status in {"unknown", "uncertain"} for item in evidence
    )
    if unresolved or (policy.transfer_cap and not exact):
        fraction = min(fraction, Fraction(3, 4))
    score = int(fraction * 20 + Fraction(1, 2)) * 5
    return MatchAssessment(
        MatchResult(version=version, state="scored", score=score, evidence=evidence),
        fraction,
        bool(exact),
    )


def score_match(
    profile: ProfileData,
    preferences: Preferences,
    job: Vacancy,
    *,
    as_of: date,
    weights: MatchingWeights,
) -> MatchResult:
    """Version 1 entry point retained for the frozen Phase 4.1 evaluation."""
    return assess_match(
        profile, preferences, job, as_of=as_of, weights=weights, policy=Calibration()
    ).result
