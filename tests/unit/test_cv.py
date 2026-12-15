from io import BytesIO

import pytest
from careerradar.candidate_profile import DOCX_MEDIA_TYPE
from careerradar.cv_parser import extract, structured_draft
from careerradar.cv_upload import extract_draft
from fastapi import HTTPException
from pypdf import PdfReader, PdfWriter

from tests.cv_fixtures import CORPUS_DIR, docx, labeled_examples, pdf, render


@pytest.mark.parametrize("example", labeled_examples(), ids=lambda example: example["id"])
def test_synthetic_cv_matches_independent_labels_with_documented_gaps(example):
    data = render(example)
    content_type = "application/pdf" if example["format"] == "pdf" else DOCX_MEDIA_TYPE
    draft = extract(data, content_type)
    expected = example["expected"].copy()
    labels = example["suggested"].copy()
    for missing in example.get("known_misses", []):
        if missing.startswith("suggested."):
            labels[missing.split(".")[1]] = []
        else:
            expected[missing] = []
    assert draft.facts.model_dump(mode="json") == expected
    assert draft.suggested.model_dump(mode="json") == labels
    assert "example.test" not in draft.model_dump_json()
    if example.get("known_misses"):
        assert draft.incomplete
    browser_fixture = CORPUS_DIR / f"{example['id']}.{example['format']}"
    if browser_fixture.exists():
        assert data == browser_fixture.read_bytes()


def protected_pdf():
    writer = PdfWriter(clone_from=PdfReader(BytesIO(pdf(["Synthetic encrypted fixture"]))))
    writer.encrypt("fixture-only")
    output = BytesIO()
    writer.write(output)
    return output.getvalue()


@pytest.mark.parametrize(
    ("data", "kind", "code"),
    [
        (b"plain text", "application/pdf", "invalid_document"),
        (b"%PDF-1.4\ninvalid body", "application/pdf", "invalid_document"),
        (pdf([]), "application/pdf", "no_text"),
        (protected_pdf(), "application/pdf", "unsafe_document"),
        (
            docx(["Synthetic"], extras={"../unsafe.xml": "fixture"}),
            DOCX_MEDIA_TYPE,
            "unsafe_document",
        ),
        (
            docx(["Synthetic"], extras={"word/vbaProject.bin": "fixture"}),
            DOCX_MEDIA_TYPE,
            "unsafe_document",
        ),
        (docx(["Synthetic"], prefix="<!DOCTYPE fixture>"), DOCX_MEDIA_TYPE, "unsafe_document"),
        (
            docx(["Synthetic"], extras={"word/document.xml": "fixture malformed"}),
            DOCX_MEDIA_TYPE,
            "invalid_document",
        ),
        (
            docx(["Synthetic"], extras={"word/media/large": b"x" * (12 * 1024 * 1024)}),
            DOCX_MEDIA_TYPE,
            "document_limits",
        ),
        (bytes.fromhex("D0CF11E0A1B11AE1"), DOCX_MEDIA_TYPE, "unsafe_document"),
    ],
    ids=[
        "mismatched-signature",
        "malformed-pdf",
        "empty-text",
        "encrypted-pdf",
        "archive-path",
        "macro-part",
        "xml-dtd",
        "malformed-docx",
        "archive-size",
        "encrypted-container",
    ],
)
async def test_private_worker_rejects_documents_with_fixed_codes(data, kind, code):
    with pytest.raises(HTTPException) as error:
        await extract_draft(data, kind)
    assert error.value.detail == code
    assert error.value.status_code == 422


def test_multiple_current_roles_have_no_seniority_suggestion():
    draft = structured_draft(
        "Experience\nSenior Developer | Example A | 2022 - Present\n"
        "Manager | Example B | 2023 - Present\nSkills: C++, .NET"
    )
    assert draft.suggested.seniority is None
    assert draft.facts.leadership == []
    assert draft.facts.skills == ["C++", ".NET"]
