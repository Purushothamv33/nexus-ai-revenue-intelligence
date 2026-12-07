import io

import pandas as pd
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db
from app.security import Principal, require_roles
from app.services.etl import load_sales

router = APIRouter(prefix="/api/data", tags=["data"])


@router.post("/upload")
async def upload_sales(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    principal: Principal = Depends(require_roles("admin", "analyst")),
) -> dict:
    if not (file.filename or "").lower().endswith(".csv"):
        raise HTTPException(status_code=400, detail="Only .csv files are supported")

    data = await file.read()
    if len(data) > get_settings().max_upload_mb * 1024 * 1024:
        raise HTTPException(status_code=413, detail="File is too large")

    try:
        df = pd.read_csv(io.BytesIO(data))
    except Exception as exc:
        raise HTTPException(status_code=400, detail="Could not parse the CSV file") from exc

    try:
        return load_sales(db, principal.tenant_id, df)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
