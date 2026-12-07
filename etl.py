"""Cleans uploaded sales CSVs and loads valid rows for one tenant."""
from decimal import Decimal

import pandas as pd
from sqlalchemy.orm import Session

from app.models import SalesRecord

TEXT_COLUMNS = ["order_id", "customer_id", "region", "product"]
REQUIRED_COLUMNS = ["order_date", *TEXT_COLUMNS, "quantity", "unit_price"]


def clean_sales_frame(df: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """Validate and normalise raw sales rows.

    Returns the rows that passed every check (with revenue computed) and a report.
    Raises ValueError if required columns are missing.
    """
    missing = [col for col in REQUIRED_COLUMNS if col not in df.columns]
    if missing:
        raise ValueError("Missing required columns: " + ", ".join(missing))

    out = pd.DataFrame(index=df.index)
    for col in TEXT_COLUMNS:
        out[col] = df[col].fillna("").astype(str).str.strip()
    out["order_date"] = pd.to_datetime(df["order_date"], errors="coerce")
    out["quantity"] = pd.to_numeric(df["quantity"], errors="coerce")
    out["unit_price"] = pd.to_numeric(df["unit_price"], errors="coerce")

    checks = {
        "invalid_date": out["order_date"].isna(),
        "missing_text": (out[TEXT_COLUMNS] == "").any(axis=1),
        "invalid_quantity": out["quantity"].isna() | (out["quantity"] <= 0),
        "invalid_unit_price": out["unit_price"].isna() | (out["unit_price"] < 0),
    }

    rejected = pd.Series(False, index=out.index)
    failed_checks = {}
    for name, mask in checks.items():
        failed_checks[name] = int(mask.sum())
        rejected |= mask

    clean = out[~rejected].copy()
    clean["quantity"] = clean["quantity"].astype(int)
    clean["unit_price"] = clean["unit_price"].round(2)
    clean["revenue"] = (clean["quantity"] * clean["unit_price"]).round(2)
    clean["order_date"] = clean["order_date"].dt.date

    report = {
        "input_rows": int(len(df)),
        "loaded_rows": int(len(clean)),
        "rejected_rows": int(rejected.sum()),
        "failed_checks": failed_checks,
    }
    return clean, report


def load_sales(db: Session, tenant_id: int, df: pd.DataFrame) -> dict:
    clean, report = clean_sales_frame(df)
    rows = [
        {
            "tenant_id": tenant_id,
            "order_id": r.order_id,
            "order_date": r.order_date,
            "customer_id": r.customer_id,
            "region": r.region,
            "product": r.product,
            "quantity": int(r.quantity),
            "unit_price": Decimal(str(r.unit_price)),
            "revenue": Decimal(str(r.revenue)),
        }
        for r in clean.itertuples(index=False)
    ]
    if rows:
        db.bulk_insert_mappings(SalesRecord, rows)
    db.commit()
    return report
