"""Import CSV de transactions."""
from __future__ import annotations

import csv
import io

from fastapi import APIRouter, BackgroundTasks, Depends, File, Query, Request, UploadFile
from fastapi.responses import Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import request_ip, require
from app.api.serializers import page
from app.core.database import get_db
from app.core.errors import AppError
from app.models import ImportBatch, User
from app.services import importer
from app.services.reports import csv_safe

router = APIRouter(prefix="/imports", tags=["Imports"])


def import_out(b: ImportBatch, with_errors: bool = False) -> dict:
    d = {"id": b.id, "filename": b.filename, "status": b.status, "total_rows": b.total_rows,
         "accepted_rows": b.accepted_rows, "rejected_rows": b.rejected_rows, "scored_rows": b.scored_rows,
         "alerts_created": b.alerts_created, "created_at": b.created_at, "completed_at": b.completed_at,
         "imported_by": None if b.importer is None else {"id": b.importer.id, "name": b.importer.name}}
    if with_errors:
        d["errors"] = b.errors_json[:200]
        d["errors_truncated"] = b.rejected_rows > len(b.errors_json) or len(b.errors_json) > 200
    return d


async def _read(file: UploadFile) -> bytes:
    from app.core.config import get_settings
    limit = get_settings().max_upload_mb * 1024 * 1024
    raw = await file.read(limit + 1)  # lecture bornée : jamais plus que la limite + 1 octet
    if len(raw) > limit:
        raise AppError(413, "file_too_large", max_mb=get_settings().max_upload_mb)
    return raw


@router.post("/preview")
async def preview(file: UploadFile = File(...), db: Session = Depends(get_db), _: User = Depends(require("imports:create"))):
    return importer.preview(db, await _read(file))


@router.post("", status_code=201)
async def create(request: Request, background: BackgroundTasks, file: UploadFile = File(...),
                 db: Session = Depends(get_db), user: User = Depends(require("imports:create"))):
    raw = await _read(file)
    batch, deferred = importer.create_import(db, user, file.filename or "import.csv", raw, request_ip(request))
    db.commit()
    if deferred:
        background.add_task(importer.score_batch_background, batch.id)
    return import_out(batch, with_errors=True)


@router.get("")
def list_imports(page_no: int = Query(1, alias="page", ge=1), page_size: int = Query(20, ge=1, le=100),
                 db: Session = Depends(get_db), _: User = Depends(require("imports:read"))):
    total = db.execute(select(func.count(ImportBatch.id))).scalar_one()
    rows = db.execute(select(ImportBatch).order_by(ImportBatch.id.desc()).limit(page_size).offset((page_no - 1) * page_size)).scalars().all()
    return page([import_out(b) for b in rows], total, page_no, page_size)


@router.get("/{import_id}")
def get_import(import_id: int, db: Session = Depends(get_db), _: User = Depends(require("imports:read"))):
    b = db.get(ImportBatch, import_id)
    if b is None:
        raise AppError(404, "not_found")
    return import_out(b, with_errors=True)


@router.get("/{import_id}/errors.csv")
def errors_csv(import_id: int, db: Session = Depends(get_db), _: User = Depends(require("imports:read"))):
    b = db.get(ImportBatch, import_id)
    if b is None:
        raise AppError(404, "not_found")
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["row", "field", "error_code", "value"])
    for e in b.errors_json:
        w.writerow([e["row"], e["field"], e["code"], csv_safe(e.get("value", ""))])
    return Response(buf.getvalue().encode("utf-8-sig"), media_type="text/csv",
                    headers={"Content-Disposition": f'attachment; filename="import_{import_id}_errors.csv"'})
