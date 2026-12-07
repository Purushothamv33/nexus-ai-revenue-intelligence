from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db
from app.models import Document
from app.security import Principal, require_roles
from app.services.rag import answer_question, ingest_pdf

router = APIRouter(prefix="/api/documents", tags=["documents"])


class AskIn(BaseModel):
    question: str = Field(min_length=3, max_length=1000)


@router.post("", status_code=status.HTTP_201_CREATED)
async def upload_document(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    principal: Principal = Depends(require_roles("admin", "analyst")),
) -> dict:
    filename = file.filename or "document.pdf"
    if not filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only PDF files are supported")

    data = await file.read()
    if len(data) > get_settings().max_upload_mb * 1024 * 1024:
        raise HTTPException(status_code=413, detail="File is too large")

    try:
        return ingest_pdf(db, principal.tenant_id, filename, data)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("")
def list_documents(
    db: Session = Depends(get_db),
    principal: Principal = Depends(require_roles("admin", "analyst", "viewer")),
) -> list[dict]:
    docs = (
        db.query(Document)
        .filter(Document.tenant_id == principal.tenant_id)
        .order_by(Document.created_at.desc())
        .all()
    )
    return [{"id": d.id, "filename": d.filename, "created_at": d.created_at.isoformat()} for d in docs]


@router.post("/ask")
def ask(
    body: AskIn,
    db: Session = Depends(get_db),
    principal: Principal = Depends(require_roles("admin", "analyst", "viewer")),
) -> dict:
    return answer_question(db, principal.tenant_id, body.question)
