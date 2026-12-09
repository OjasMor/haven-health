"""Records, lab series, timeline and stored files. Owner: vault."""

from __future__ import annotations

import re
from typing import get_args
from urllib.parse import quote

from fastapi import APIRouter, Query, Request, Response
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel

from haven.api.deps import ERROR_RESPONSES, vault
from haven.contracts import (
    FileRef,
    Import,
    ImportMove,
    ImportMoveResult,
    LabSeries,
    Record,
    RecordCreate,
    RecordIn,
    RecordKind,
    RecordPage,
    RecordPatch,
    RecordQuery,
    TimelineMonth,
)
from haven.errors import BadRequest, NotFound

router = APIRouter(prefix="/api", tags=["records"], responses=ERROR_RESPONSES)

# Shown inside the app; anything else downloads as a plain file (never rendered as HTML or
# SVG in Haven's own origin).
INLINE_TYPES = {
    "application/pdf", "image/png", "image/jpeg", "image/gif", "image/webp", "image/heic",
    "image/tiff", "text/plain",
}


@router.get("/records", response_model=RecordPage)
def list_records(
    request: Request,
    member_id: str | None = None,
    kind: list[RecordKind] | None = Query(None, description="Repeat for several kinds"),
    q: str | None = None,
    from_: str | None = Query(None, alias="from"),
    to: str | None = None,
    import_id: str | None = None,
    reviewed: bool | None = None,
    limit: int = Query(50, ge=1, le=500),
    cursor: str | None = None,
) -> RecordPage:
    query = RecordQuery(
        member_id=member_id, kinds=kind or None, q=q, from_=from_, to=to,
        import_id=import_id, reviewed=reviewed, limit=limit, cursor=cursor,
    )
    return vault(request).list_records(query)


@router.post("/records", response_model=Record, status_code=201)
def create_record(body: RecordCreate, request: Request) -> Record:
    v = vault(request)
    v.check_access(body.member_id)
    rec = RecordIn(**body.model_dump(), source="manual", confidence=1.0, reviewed=True)
    return v.upsert_record(rec).record


@router.get("/records/{record_id}", response_model=Record)
def get_record(record_id: str, request: Request) -> Record:
    return vault(request).get_record(record_id)


@router.patch("/records/{record_id}", response_model=Record)
def update_record(record_id: str, body: RecordPatch, request: Request) -> Record:
    v = vault(request)
    v.get_record(record_id)  # 404 / 423 first
    if body.member_id:
        v.check_access(body.member_id)
    return v.update_record(record_id, body)


@router.delete("/records/{record_id}", status_code=204)
def delete_record(record_id: str, request: Request) -> Response:
    v = vault(request)
    v.get_record(record_id)
    v.delete_record(record_id)
    return Response(status_code=204)


@router.get("/members/{member_id}/labs", response_model=list[LabSeries])
def member_labs(
    member_id: str,
    request: Request,
    kind: list[RecordKind] | None = Query(
        None, description='Default ["lab"] (Results); ["vital"] for Health trends'
    ),
    key: str | None = Query(None, description="Only this series"),
) -> list[LabSeries]:
    return vault(request).lab_series(member_id, key=key, kinds=tuple(kind or ("lab",)))


@router.get("/members/{member_id}/timeline", response_model=list[TimelineMonth])
def member_timeline(
    member_id: str,
    request: Request,
    from_: str | None = Query(None, alias="from"),
    to: str | None = None,
    kinds: str | None = Query(None, description="Comma-separated RecordKind list"),
) -> list[TimelineMonth]:
    kind_list = None
    if kinds:
        allowed = set(get_args(RecordKind))
        kind_list = [k.strip() for k in kinds.split(",") if k.strip()]
        unknown = [k for k in kind_list if k not in allowed]
        if unknown:
            raise BadRequest(f"Haven does not know the record kind {unknown[0]!r}.")
    return vault(request).timeline(member_id, from_=from_, to=to, kinds=kind_list)


def _disposition(kind: str, name: str | None) -> str:
    safe = re.sub(r'[\x00-\x1f"\\/]+', "_", name or "file").strip() or "file"
    ascii_name = safe.encode("ascii", "replace").decode().replace("?", "_")
    return f"{kind}; filename=\"{ascii_name}\"; filename*=UTF-8''{quote(safe)}"


@router.get(
    "/files/{file_id}",
    response_class=FileResponse,
    responses={200: {"content": {"application/octet-stream": {}}}},
)
def get_file(file_id: str, request: Request, download: bool = False):
    """The stored original, decrypted on the fly. PDFs, pictures and plain text open in the
    app; anything else (and ``?download=true``) downloads."""
    v = vault(request)
    ref = v.get_file(file_id)
    v.check_file_access(file_id)
    mime = (ref.mime or "").split(";")[0].strip().lower()
    inline = mime in INLINE_TYPES and not download
    headers = {"Content-Disposition": _disposition("inline" if inline else "attachment", ref.original_name)}
    if ref.bytes is not None:
        headers["Content-Length"] = str(ref.bytes)
    return StreamingResponse(
        v.iter_file(file_id),
        media_type=mime if inline else "application/octet-stream",
        headers=headers,
    )


@router.get(
    "/files/{file_id}/preview",
    response_class=FileResponse,
    responses={200: {"content": {"image/png": {}}},
               204: {"description": "No preview for this document (header X-Haven-Preview: none)"}},
)
def get_file_preview(file_id: str, request: Request):
    v = vault(request)
    v.get_file(file_id)
    v.check_file_access(file_id)
    chunks = v.iter_preview(file_id)
    if chunks is None:
        # Typed "no preview" (Word files, text, C-CDA...): show an icon, no failed request.
        return Response(status_code=204, headers={"X-Haven-Preview": "none"})
    return StreamingResponse(chunks, media_type="image/png")


@router.get("/files/{file_id}/info", response_model=FileRef)
def get_file_info(file_id: str, request: Request) -> FileRef:
    """What a stored document is (name, type, size, ``has_preview``, ``has_text``)."""
    v = vault(request)
    ref = v.get_file(file_id)
    v.check_file_access(file_id)
    return ref


class FileText(BaseModel):
    """``GET /api/files/{id}/text``: the text Haven read from a document (or OCR of a photo)."""

    text: str


@router.get("/files/{file_id}/text", response_model=FileText)
def get_file_text(file_id: str, request: Request) -> FileText:
    """The document's text, for the viewer beside the picture. 404 when there is none
    (check ``has_text`` on ``/info`` first); 423 while its person is locked."""
    v = vault(request)
    v.get_file(file_id)
    v.check_file_access(file_id)
    text = v.file_text(file_id)
    if not text:
        raise NotFound("Haven has no text for this document.")
    return FileText(text=text)


# Whole-import actions (record edit screens). Declared here because they change records;
# the import list and review live in api/imports.py.
@router.post("/imports/{import_id}/move", response_model=ImportMoveResult, response_model_by_alias=True)
def move_import(import_id: str, body: ImportMove, request: Request) -> ImportMoveResult:
    """Give every record of an import to another family member (locks respected on both).
    Answers what really moved (``moved``, ``already_had``, ``message``); ``moved: 0`` means
    nothing changed."""
    return vault(request).move_import(import_id, body.member_id)


@router.delete("/imports/{import_id}", status_code=204)
def delete_import(
    import_id: str,
    request: Request,
    records: bool = Query(True, description="Also delete the records it made (default)"),
) -> Response:
    """Remove an import; by default with its records, and the document and preview when
    nothing else uses them. ``?records=false`` keeps the records."""
    vault(request).delete_import(import_id, records=records)
    return Response(status_code=204)
