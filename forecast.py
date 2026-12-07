"""Revenue forecasting and customer churn scoring for one tenant."""
import numpy as np
import pandas as pd
from sklearn.linear_model import LinearRegression, LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import SalesRecord

FEATURES = ["recency_days", "frequency", "monetary"]
MIN_MONTHS_FOR_TREND = 3
MIN_CUSTOMERS_FOR_MODEL = 10


def _sales_frame(db: Session, tenant_id: int) -> pd.DataFrame:
    rows = db.execute(
        select(SalesRecord.order_date, SalesRecord.customer_id, SalesRecord.revenue).where(
            SalesRecord.tenant_id == tenant_id
        )
    ).all()
    df = pd.DataFrame([tuple(r) for r in rows], columns=["order_date", "customer_id", "revenue"])
    if df.empty:
        return df
    df["order_date"] = pd.to_datetime(df["order_date"])
    df["revenue"] = df["revenue"].astype(float)
    return df


def forecast_revenue(db: Session, tenant_id: int, months_ahead: int = 3) -> dict:
    df = _sales_frame(db, tenant_id)
    if df.empty:
        return {"history": [], "forecast": [], "note": "No sales data yet. Upload a CSV first."}

    monthly = df.groupby(df["order_date"].dt.to_period("M"))["revenue"].sum().sort_index()
    history = [{"month": str(p), "revenue": round(float(v), 2)} for p, v in monthly.items()]

    if len(monthly) < MIN_MONTHS_FOR_TREND:
        return {
            "history": history,
            "forecast": [],
            "note": f"At least {MIN_MONTHS_FOR_TREND} months of data are needed for a forecast.",
        }

    x = np.arange(len(monthly)).reshape(-1, 1)
    model = LinearRegression().fit(x, monthly.values)
    future_x = np.arange(len(monthly), len(monthly) + months_ahead).reshape(-1, 1)
    predictions = np.maximum(model.predict(future_x), 0)

    last_period = monthly.index[-1]
    forecast = [
        {"month": str(last_period + step), "revenue": round(float(value), 2)}
        for step, value in enumerate(predictions, start=1)
    ]
    return {
        "method": "linear_trend",
        "history": history,
        "forecast": forecast,
        "note": "Directional estimate from a linear trend. Use it as a planning guide, not a precise prediction.",
    }


def _customer_features(frame: pd.DataFrame, as_of: pd.Timestamp) -> pd.DataFrame:
    feats = frame.groupby("customer_id").agg(
        last=("order_date", "max"),
        frequency=("order_date", "count"),
        monetary=("revenue", "sum"),
    )
    feats["recency_days"] = (as_of - feats["last"]).dt.days
    return feats


def churn_risk(db: Session, tenant_id: int, horizon_days: int = 90, top_n: int = 20) -> dict:
    """Score each customer's likelihood of not buying in the last `horizon_days`.

    The model is trained on a historical snapshot: features are computed before the
    cutoff, and the label is whether the customer bought again after it. If there is
    not enough history, a recency heuristic is used instead.
    """
    df = _sales_frame(db, tenant_id)
    if df.empty:
        return {"method": None, "customers": [], "note": "No sales data yet. Upload a CSV first."}

    now = df["order_date"].max()
    cutoff = now - pd.Timedelta(days=horizon_days)
    past = df[df["order_date"] <= cutoff]
    buyers_after_cutoff = set(df.loc[df["order_date"] > cutoff, "customer_id"])

    current = _customer_features(df, now)
    method = "recency_heuristic"

    if not past.empty:
        labelled = _customer_features(past, cutoff)
        if len(labelled) >= MIN_CUSTOMERS_FOR_MODEL:
            labels = (~labelled.index.isin(list(buyers_after_cutoff))).astype(int)
            if np.unique(labels).size == 2:
                model = make_pipeline(StandardScaler(), LogisticRegression(max_iter=1000))
                model.fit(labelled[FEATURES].values, labels)
                current["churn_probability"] = model.predict_proba(current[FEATURES].values)[:, 1]
                method = "logistic_regression"

    if method == "recency_heuristic":
        current["churn_probability"] = (current["recency_days"] / horizon_days).clip(0, 1)

    top = current.sort_values("churn_probability", ascending=False).head(top_n)
    customers = [
        {
            "customer_id": str(customer_id),
            "churn_probability": round(float(row["churn_probability"]), 3),
            "recency_days": int(row["recency_days"]),
            "frequency": int(row["frequency"]),
            "revenue": round(float(row["monetary"]), 2),
        }
        for customer_id, row in top.iterrows()
    ]
    return {"method": method, "horizon_days": horizon_days, "customers": customers}
