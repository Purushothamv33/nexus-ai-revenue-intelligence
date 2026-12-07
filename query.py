from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.exc import SQLAlchemyError

from app.security import Principal, require_roles
from app.services.text_to_sql import generate_sql, run_for_tenant

router = APIRouter(prefix="/api/query", tags=["text-to-sql"])


class QueryIn(BaseModel):
    question: str | None = Field(default=None, max_length=500)
    # Optional: run a SQL query directly (still validated and read-only).
    sql: str | None = Field(default=None, max_length=5000)


@router.post("")
def run_query(
    body: QueryIn,
    principal: Principal = Depends(require_roles("admin", "analyst")),
) -> dict:
    if body.sql:
        sql = body.sql
    elif body.question:
        sql = generate_sql(body.question)
    else:
        raise HTTPException(status_code=400, detail="Provide a question or a sql query")

    try:
        result = run_for_tenant(principal.tenant_id, sql)
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=400,
            detail="The query failed to run. Check it against the sales_records table.",
        ) from exc

    return {"question": body.question, **result}
