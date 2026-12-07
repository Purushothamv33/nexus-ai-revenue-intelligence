from fastapi import APIRouter, Depends
from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import SalesRecord
from app.security import Principal, require_roles
from app.services.forecast import churn_risk, forecast_revenue

router = APIRouter(prefix="/api/analytics", tags=["analytics"])

ANY_ROLE = require_roles("admin", "analyst", "viewer")


@router.get("/summary")
def summary(db: Session = Depends(get_db), principal: Principal = Depends(ANY_ROLE)) -> dict:
    tenant_filter = SalesRecord.tenant_id == principal.tenant_id
    totals = db.execute(
        select(
            func.coalesce(func.sum(SalesRecord.revenue), 0),
            func.count(SalesRecord.id),
            func.count(func.distinct(SalesRecord.customer_id)),
        ).where(tenant_filter)
    ).one()
    by_region = db.execute(
        select(SalesRecord.region, func.sum(SalesRecord.revenue).label("revenue"))
        .where(tenant_filter)
        .group_by(SalesRecord.region)
        .order_by(desc("revenue"))
        .limit(10)
    ).all()

    return {
        "total_revenue": round(float(totals[0]), 2),
        "orders": int(totals[1]),
        "customers": int(totals[2]),
        "by_region": [{"region": region, "revenue": round(float(value), 2)} for region, value in by_region],
    }


@router.get("/forecast")
def forecast(db: Session = Depends(get_db), principal: Principal = Depends(ANY_ROLE)) -> dict:
    return forecast_revenue(db, principal.tenant_id)


@router.get("/churn")
def churn(db: Session = Depends(get_db), principal: Principal = Depends(ANY_ROLE)) -> dict:
    return churn_risk(db, principal.tenant_id)
