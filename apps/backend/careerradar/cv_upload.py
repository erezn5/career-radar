"""Bounded private request bodies and lifecycle of the temporary CV worker."""

import asyncio
import sys
from subprocess import DEVNULL, PIPE

from fastapi import HTTPException, Request
from starlette.requests import ClientDisconnect

from careerradar.candidate_profile import DOCX_MEDIA_TYPE, CvDraft

CV_TYPES = {"application/pdf", DOCX_MEDIA_TYPE}
CV_ERRORS = {
    "invalid_document": 422,
    "unsafe_document": 422,
    "document_limits": 422,
    "no_text": 422,
}
BODY_DEADLINE = 5
PARSE_DEADLINE = 5


async def read_private_body(request: Request, maximum: int) -> bytes:
    length = request.headers.get("content-length")
    if length is not None:
        if not length.isascii() or not length.isdecimal() or len(length) > 12:
            raise HTTPException(400, "invalid_body")
        if int(length) > maximum:
            raise HTTPException(413, "file_too_large")
    data = bytearray()
    try:
        async with asyncio.timeout(BODY_DEADLINE):
            async for chunk in request.stream():
                if len(data) + len(chunk) > maximum:
                    raise HTTPException(413, "file_too_large")
                data.extend(chunk)
    except TimeoutError:
        raise HTTPException(408, "upload_timeout") from None
    except ClientDisconnect:
        raise HTTPException(400, "invalid_body") from None
    return bytes(data)


async def extract_draft(data: bytes, content_type: str) -> CvDraft:
    # An isolated interpreter keeps parser work off the API event loop. Do not pass
    # application secrets, filenames, paths from the client or file contents as arguments.
    process = await asyncio.create_subprocess_exec(
        sys.executable,
        "-I",
        "-m",
        "careerradar.cv_parser",
        content_type,
        stdin=PIPE,
        stdout=PIPE,
        stderr=DEVNULL,
        env={},
    )
    try:
        async with asyncio.timeout(PARSE_DEADLINE):
            output, _ = await process.communicate(data)
    except TimeoutError:
        raise HTTPException(422, "document_limits") from None
    finally:
        if process.returncode is None:
            try:
                process.kill()
            except ProcessLookupError:
                pass
            await process.communicate()
    if process.returncode:
        raise HTTPException(422, "document_limits")
    code = output.strip().decode("utf-8", errors="replace")
    if code in CV_ERRORS:
        raise HTTPException(CV_ERRORS[code], code)
    try:
        return CvDraft.model_validate_json(output)
    except ValueError:
        raise HTTPException(422, "invalid_document") from None
