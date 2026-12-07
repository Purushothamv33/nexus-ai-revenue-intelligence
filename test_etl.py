import pandas as pd
import pytest

from app.services.etl import clean_sales_frame


def valid_row(**overrides):
    row = {
        "order_id": "A1",
        "order_date": "2026-01-05",
        "customer_id": "C1",
        "region": "South",
        "product": "Widget",
        "quantity": 2,
        "unit_price": 10.5,
    }
    row.update(overrides)
    return row


def test_valid_rows_are_loaded_with_revenue():
    df = pd.DataFrame([valid_row()])

    clean, report = clean_sales_frame(df)

    assert report["loaded_rows"] == 1
    assert report["rejected_rows"] == 0
    assert clean.iloc[0]["revenue"] == 21.0


def test_bad_rows_are_rejected_and_counted():
    df = pd.DataFrame(
        [
            valid_row(),
            valid_row(order_id="A2", order_date="not-a-date"),
            valid_row(order_id="A3", quantity=0),
            valid_row(order_id="A4", customer_id=None),
        ]
    )

    clean, report = clean_sales_frame(df)

    assert report["input_rows"] == 4
    assert report["loaded_rows"] == 1
    assert report["rejected_rows"] == 3
    assert report["failed_checks"]["invalid_date"] == 1
    assert report["failed_checks"]["invalid_quantity"] == 1
    assert report["failed_checks"]["missing_text"] == 1
    assert list(clean["order_id"]) == ["A1"]


def test_missing_required_columns_raise():
    with pytest.raises(ValueError, match="Missing required columns"):
        clean_sales_frame(pd.DataFrame([{"order_id": "A1"}]))
