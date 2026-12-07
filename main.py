from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from app.config import get_settings, validate_jwt_secret
from app.routers import analytics, auth, data, documents, query
from app.services.llm import LLMError
from app.services.text_to_sql import SQLRejected

validate_jwt_secret(get_settings().jwt_secret)

app = FastAPI(
    title="NexusAI",
    version="0.1.0",
    description="Multi-tenant business intelligence and AI operations platform.",
)

for router in (auth.router, data.router, analytics.router, query.router, documents.router):
    app.include_router(router)


@app.exception_handler(LLMError)
async def llm_error_handler(request: Request, exc: LLMError) -> JSONResponse:
    return JSONResponse(status_code=503, content={"detail": str(exc)})


@app.exception_handler(SQLRejected)
async def sql_rejected_handler(request: Request, exc: SQLRejected) -> JSONResponse:
    return JSONResponse(status_code=400, content={"detail": str(exc)})


@app.get("/api/health", tags=["meta"])
def health() -> dict:
    return {"status": "ok"}


# Mounted last so API routes take precedence over the static portal.
STATIC_DIR = Path(__file__).resolve().parent / "static"
app.mount("/", StaticFiles(directory=STATIC_DIR, html=True), name="static")
