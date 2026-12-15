"""Bounded text-only CV parser, invoked by the API in a short-lived subprocess."""

import logging
import re
import resource
import sys
import unicodedata
from io import BytesIO
from pathlib import PurePosixPath
from xml.etree.ElementTree import Element
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile

from defusedxml.common import DefusedXmlException  # type: ignore[import-untyped]
from defusedxml.ElementTree import fromstring  # type: ignore[import-untyped]
from pypdf import PdfReader
from pypdf.generic import DictionaryObject

from careerradar.candidate_profile import (
    DOCX_MEDIA_TYPE,
    MAX_CV_UPLOAD_BYTES,
    MAX_ITEM_LENGTH,
    MAX_ITEMS,
    MAX_ROLES,
    CvDraft,
    ProfileFacts,
    ProfileLabels,
    Role,
)
from careerradar.intelligence.normalization import classify, matching_text

MAX_XML = 2 * 1024 * 1024
MAX_TEXT = 60_000
MAX_PAGES = 12
WORD = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
CONTENT = "{http://schemas.openxmlformats.org/package/2006/content-types}"
SECTIONS = {
    "experience": (
        "experience",
        "work experience",
        "employment",
        "ניסיון מקצועי",
        "ניסיון תעסוקתי",
    ),
    "skills": ("skills", "technical skills", "כישורים", "מיומנויות", "כישורים טכניים"),
    "leadership": ("leadership", "leadership experience", "ניהול", "ניסיון ניהולי"),
    "education": ("education", "השכלה"),
    "certifications": ("certifications", "הסמכות"),
    "languages": ("languages", "שפות"),
    "achievements": ("achievements", "הישגים"),
}
HEADINGS = {matching_text(name): key for key, names in SECTIONS.items() for name in names}
PERIOD = r"(?:19|20)[0-9]{2}(?:-(?:0[1-9]|1[0-2]))?"
CURRENT = {"present", "current", "כיום", "היום", "עד היום"}
RANGE = re.compile(
    rf"(?P<start>{PERIOD})\s*[\u2013\u2014-]\s*(?P<end>{PERIOD}|present|current|עד היום|היום|כיום)?",
    re.IGNORECASE,
)
ROLE_AT = re.compile(r"\s+(?:at|ב־|ב-)\s*|\s+@\s+", re.IGNORECASE)
HEADER = re.compile(r"[|\uff5c]")


class CvError(ValueError):
    """A fixed diagnostic code, independent of input values."""


def xml_part(archive: ZipFile, name: str) -> Element:
    with archive.open(name) as stream:
        data = stream.read(MAX_XML + 1)
    if len(data) > MAX_XML:
        raise CvError("document_limits")
    element: Element = fromstring(data, forbid_dtd=True, forbid_entities=True, forbid_external=True)
    return element


def docx_text(data: bytes) -> str:
    with ZipFile(BytesIO(data)) as archive:
        entries = archive.infolist()
        if len(entries) > 150 or sum(entry.file_size for entry in entries) > 12 * 1024 * 1024:
            raise CvError("document_limits")
        names: set[str] = set()
        for entry in entries:
            name = entry.filename.casefold()
            if (
                not name
                or name in names
                or "\\" in name
                or ":" in name
                or name.startswith("/")
                or ".." in PurePosixPath(name).parts
                or entry.flag_bits & 1
                or entry.compress_type not in {ZIP_STORED, ZIP_DEFLATED}
                or "vbaproject" in name
                or "vbadata" in name
                or name.startswith(("word/embeddings/", "word/activex/"))
            ):
                raise CvError("unsafe_document")
            names.add(name)

        types = xml_part(archive, "[Content_Types].xml")
        if types.tag != CONTENT + "Types" or not any(
            item.tag == CONTENT + "Override"
            and item.get("PartName") == "/word/document.xml"
            and item.get("ContentType")
            == "application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"
            for item in types
        ):
            raise CvError("invalid_document")
        document = xml_part(archive, "word/document.xml")
        body = document.find(WORD + "body")
        if document.tag != WORD + "document" or body is None:
            raise CvError("invalid_document")
        # Only Word's text and paragraph boundaries. Links and all other parts are ignored.
        return "\n".join(
            "".join(node.text or "" for node in paragraph.iter(WORD + "t"))
            for paragraph in body.iter(WORD + "p")
        )


def pdf_text(data: bytes) -> str:
    reader = PdfReader(
        BytesIO(data),
        strict=True,
        root_object_recovery_limit=200,
        xref_stream_maximum_entries=20_000,
    )
    if reader.is_encrypted:
        raise CvError("unsafe_document")
    root = reader.root_object
    if any(key in root for key in ("/OpenAction", "/AA", "/AcroForm", "/AF", "/Collection")):
        raise CvError("unsafe_document")
    names = root.get("/Names")
    if names is not None:
        names = names.get_object()
        if not isinstance(names, DictionaryObject) or any(
            key in names for key in ("/JavaScript", "/EmbeddedFiles")
        ):
            raise CvError("unsafe_document")
    if len(reader.pages) > MAX_PAGES:
        raise CvError("document_limits")
    parts: list[str] = []
    length = 0
    for page in reader.pages:
        if "/AA" in page or "/AF" in page:
            raise CvError("unsafe_document")
        references = page.get("/Annots")
        if references is not None:
            for reference in references.get_object():
                annotation = reference.get_object()
                if not isinstance(annotation, DictionaryObject):
                    raise CvError("invalid_document")
                if annotation.get("/Subtype") != "/Link" or "/AA" in annotation:
                    raise CvError("unsafe_document")
                action = annotation.get("/A")
                if action is not None:
                    action = action.get_object()
                    if (
                        not isinstance(action, DictionaryObject)
                        or action.get("/S")
                        not in {
                            "/URI",
                            "/GoTo",
                        }
                        or "/Next" in action
                    ):
                        raise CvError("unsafe_document")
        part = page.extract_text()
        length += len(part)
        if length > MAX_TEXT:
            raise CvError("document_limits")
        parts.append(part)
    return "\n".join(parts)


def structured_draft(text: str) -> CvDraft:
    # Strip control and direction overrides, then keep the original written case and spelling.
    clean = "".join(
        char for char in text if char in "\r\n\t" or unicodedata.category(char)[0] != "C"
    )
    fields: dict[str, list[str]] = {key: [] for key in SECTIONS if key != "experience"}
    roles: list[Role] = []
    section = ""
    incomplete = False
    for original in clean.splitlines():
        line = original.strip().lstrip("•▪◦-\u2013 ").strip()
        if not line:
            continue
        heading, separator, inline = line.partition(":")
        if (known := HEADINGS.get(matching_text(heading))) is not None:
            section = known
            if not separator or not inline.strip():
                continue
            line = inline.strip()
        elif separator and len(heading.split()) <= 5:
            # Unknown headings terminate the recognized section, including contact sections.
            section = ""
        if not section:
            continue
        if section == "experience":
            slots = [value.strip() for value in HEADER.split(line)]
            title, *details = slots
            employer: str | None = None
            period = RANGE.fullmatch(details[-1]) if details else None
            if period:
                details.pop()
            if len(details) == 1:
                employer = details[0] or None
            elif not details:
                title, *company = ROLE_AT.split(title, maxsplit=1)
                employer = company[0] if company else None
            if len(details) > 1 or not (employer or period) or not title:
                incomplete = True
                continue
            if len(roles) >= MAX_ROLES or any(
                len(value) > MAX_ITEM_LENGTH for value in (title, employer or "")
            ):
                incomplete = True
                continue
            end = period["end"] if period else None
            roles.append(
                Role(
                    title=title,
                    employer=employer,
                    start=period["start"] if period else None,
                    end="present" if end and end.casefold() in CURRENT else end,
                )
            )
            continue
        parts = re.split(r"[,;]", line) if section in {"skills", "languages"} else [line]
        for part in parts:
            part = part.strip()
            # Exclude obvious contact data and avoid silently truncating evidence.
            if not part or "@" in part or "://" in part:
                continue
            items = fields[section]
            if part in items:
                continue
            if len(items) == MAX_ITEMS or len(part) > MAX_ITEM_LENGTH:
                incomplete = True
                continue
            items.append(part)
    facts = ProfileFacts(roles=roles, **fields)
    # Past titles can inform categories. Only an explicitly current, unambiguous title
    # contributes a seniority suggestion. Leadership evidence is never inferred.
    signals = [classify(role.title, [], "") for role in roles]
    current = [signal for role, signal in zip(roles, signals, strict=True) if role.end == "present"]
    seniority = current[0].seniority if len(current) == 1 else None
    categories = sorted({category for signal in signals for category in signal.categories})
    return CvDraft(
        facts=facts,
        suggested=ProfileLabels(categories=categories, seniority=seniority),
        incomplete=incomplete or not roles or not fields["skills"],
    )


def extract(data: bytes, content_type: str) -> CvDraft:
    if not data or len(data) > MAX_CV_UPLOAD_BYTES:
        raise CvError("document_limits")
    if data.startswith(bytes.fromhex("D0CF11E0A1B11AE1")) and content_type == DOCX_MEDIA_TYPE:
        raise CvError("unsafe_document")
    if content_type == "application/pdf" and data.startswith(b"%PDF-"):
        text = pdf_text(data)
    elif content_type == DOCX_MEDIA_TYPE and data.startswith(b"PK\x03\x04"):
        text = docx_text(data)
    else:
        raise CvError("invalid_document")
    if len(text) > MAX_TEXT:
        raise CvError("document_limits")
    if not any(char.isalnum() for char in text):
        raise CvError("no_text")
    return structured_draft(text)


def main() -> None:
    logging.disable(logging.CRITICAL)
    # Wall time is enforced by the API. Linux also limits address space.
    resource.setrlimit(resource.RLIMIT_CPU, (3, 3))
    if sys.platform.startswith("linux"):
        resource.setrlimit(resource.RLIMIT_AS, (384 * 1024 * 1024,) * 2)
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    try:
        draft = extract(sys.stdin.buffer.read(MAX_CV_UPLOAD_BYTES + 1), sys.argv[1])
    except CvError as exc:
        print(str(exc))
    except DefusedXmlException:
        print("unsafe_document")
    except Exception:
        print("invalid_document")
    else:
        print(draft.model_dump_json())


if __name__ == "__main__":
    main()
