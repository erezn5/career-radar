"""Render the independently labeled, entirely fictional CV evaluation corpus."""

import json
from io import BytesIO
from pathlib import Path
from xml.sax.saxutils import escape
from zipfile import ZipFile, ZipInfo

CORPUS_DIR = Path(__file__).parent / "fixtures" / "cv"
TYPES = """<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>
</Types>"""


def docx(lines, *, table=False, prefix="", extras=None):
    paragraphs = [f"<w:p><w:r><w:t>{escape(line)}</w:t></w:r></w:p>" for line in lines]
    contents = "".join(paragraphs)
    if table:
        contents = (
            "<w:tbl>"
            + "".join(f"<w:tr><w:tc>{paragraph}</w:tc></w:tr>" for paragraph in paragraphs)
            + "</w:tbl>"
        )
    xml = (
        prefix
        + '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        + f"<w:body>{contents}</w:body></w:document>"
    )
    output = BytesIO()
    with ZipFile(output, "w") as archive:
        for name, part in {
            "[Content_Types].xml": TYPES,
            "word/document.xml": xml,
            **(extras or {}),
        }.items():
            archive.writestr(ZipInfo(name), part)
    return output.getvalue()


def pdf(lines):
    content = b"BT /F1 11 Tf 13 TL 42 760 Td\n"
    for line in lines:
        literal = line.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        content += f"({literal}) Tj T*\n".encode("ascii")
    content += b"ET\n"
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792]"
        b" /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        f"<< /Length {len(content)} >>\nstream\n".encode() + content + b"endstream",
    ]
    data = b"%PDF-1.4\n"
    offsets = []
    for number, item in enumerate(objects, 1):
        offsets.append(len(data))
        data += f"{number} 0 obj\n".encode() + item + b"\nendobj\n"
    xref = f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    xref += b"".join(f"{offset:010} 00000 n \n".encode() for offset in offsets)
    trailer = f"trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n{len(data)}\n%%EOF\n".encode()
    return data + xref + trailer


def labeled_examples():
    return json.loads((CORPUS_DIR / "corpus.json").read_text())


def render(example):
    if example["format"] == "pdf":
        return pdf(example["lines"])
    return docx(example["lines"], table=example["layout"] == "table")


if __name__ == "__main__":
    for example in labeled_examples():
        if example["id"] in {"english-pdf", "hebrew-docx"}:
            name = f"{example['id']}.{example['format']}"
            (CORPUS_DIR / name).write_bytes(render(example))
