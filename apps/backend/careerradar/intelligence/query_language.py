"""Versioned retrieval variants used by the preview and offline evaluation."""

import re
from enum import IntEnum

from careerradar.intelligence.normalization import matching_text


class SearchStage(IntEnum):
    LEXICAL = 1
    NORMALIZED = 2
    SYNONYMS = 3
    BILINGUAL = 4
    TRIGRAM = 5
    RANKED = 6


HEBREW_ACRONYM = re.compile(r'(?<=[א-ת])["\u05f4](?=[א-ת])')
TYPOGRAPHY = str.maketrans(
    {"\u201c": '"', "\u201d": '"', "\u05be": " ", "\u2010": "-", "\u2011": "-"}
)
STRUCTURED = re.compile(r'(?<!\w)-\S|"|(?:^|\s)or(?:\s|$)', re.IGNORECASE)
PROFESSIONS = (
    (
        (
            "backend engineer",
            "backend software engineer",
            "backend developer",
            "distributed storage",
            "server-side engineer",
        ),
        ("מפתח תוכנה", "מפתחת תוכנה", "מהנדס תוכנה", "מהנדסת תוכנה", "מפתח בקאנד"),
    ),
    (
        (
            "data engineer",
            "data engineering",
            "warehouse pipelines",
            "etl engineer",
            "data pipelines",
        ),
        ("מהנדס נתונים", "מהנדסת נתונים", "הנדסת נתונים", "צינורות נתונים"),
    ),
    (
        ("security analyst", "cybersecurity analyst", "threat investigation", "soc analyst"),
        ("אנליסטית אבטחת מידע", "אנליסט אבטחת מידע", "אנליסטית הגנת מידע", "אבטחת מידע"),
    ),
    (
        (
            "platform engineer",
            "platform reliability engineer",
            "site reliability",
            "sre",
            "devops",
            "infrastructure engineer",
        ),
        ("מהנדס תשתיות", "מהנדסת תשתיות", "תשתיות ענן", "דבאופס"),
    ),
    (
        ("product manager", "product strategy", "product management", "product owner"),
        ("מנהלת מוצר", "מנהל מוצר", "ניהול מוצר", "אסטרטגיית מוצר"),
    ),
    (
        ("product designer", "interaction design", "ux designer", "experience designer"),
        ("מעצבת מוצר", "מעצב מוצר", "עיצוב ממשק", "עיצוב מוצר"),
    ),
    (
        ("design lead", "visual design leadership", "design manager", "creative lead"),
        ("מובילת עיצוב", "מוביל עיצוב", "הובלת עיצוב"),
    ),
    (
        ("quality assurance", "test automation", "qa", "test engineer", "sdet"),
        ("בדיקות תוכנה", "בודק תוכנה", "בודקת תוכנה", "אוטומציית בדיקות"),
    ),
    (
        ("ios developer", "apple mobile engineer", "swift developer", "mobile app developer"),
        ("פיתוח מובייל", "מפתח ios", "מפתחת ios", "פיתוח אפליקציות"),
    ),
    (
        (
            "frontend engineer",
            "frontend developer",
            "front end engineer",
            "client-side engineer",
            "ui engineer",
        ),
        ("מהנדסת פרונטאנד", "מהנדס פרונטאנד", "מפתח פרונטאנד", "מפתחת פרונטאנד"),
    ),
    (
        ("cpp engineer", "embedded firmware", "embedded engineer", "firmware engineer"),
        ("מהנדס קושחה", "מהנדסת קושחה", "מהנדס אמבדד", "פיתוח קושחה"),
    ),
    (
        ("machine learning engineer", "applied modeling", "ml engineer", "applied scientist"),
        ("מהנדסת למידת מכונה", "מהנדס למידת מכונה", "למידת מכונה"),
    ),
)


def normalized_search_text(value: str) -> str:
    normalized = matching_text(value).translate(TYPOGRAPHY)
    return " ".join(HEBREW_ACRONYM.sub("", normalized).split())


def normalized_query(value: str, stage: SearchStage) -> str:
    return (
        normalized_search_text(value) if stage >= SearchStage.NORMALIZED else matching_text(value)
    )


def plain_query(value: str) -> bool:
    return bool(value) and STRUCTURED.search(value) is None


def query_alternatives(value: str, stage: SearchStage) -> tuple[str, ...]:
    if stage < SearchStage.SYNONYMS or not plain_query(value):
        return ()
    matches = []
    for english, hebrew in PROFESSIONS:
        for language, other in ((english, hebrew), (hebrew, english)):
            for phrase in language:
                found = re.search(r"(?<!\w)" + re.escape(phrase) + r"(?!\w)", value)
                if found is not None:
                    matches.append((found, language, other))
    if not matches:
        return ()
    match, language, other = max(matches, key=lambda item: (len(item[0][0]), -item[0].start()))
    same_language = [phrase for phrase in language if phrase != match[0]]
    # Keep the request bounded and reserve room for the other language.
    replacements = (
        same_language[:3] if stage < SearchStage.BILINGUAL else same_language[:2] + list(other[:2])
    )
    return tuple(
        dict.fromkeys(
            value[: match.start()] + phrase + value[match.end() :] for phrase in replacements
        )
    )
