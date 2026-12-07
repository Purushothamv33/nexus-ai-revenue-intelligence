import pytest

from app.services.text_to_sql import SQLRejected, validate_sql


def test_simple_select_is_allowed_and_row_limited():
    safe = validate_sql("SELECT region, SUM(revenue) AS total FROM sales_records GROUP BY region;")

    assert safe.startswith("SELECT * FROM (")
    assert "LIMIT" in safe


def test_cte_over_allowed_table_is_allowed():
    safe = validate_sql(
        "WITH monthly AS (SELECT order_date, revenue FROM sales_records) SELECT * FROM monthly"
    )

    assert "LIMIT" in safe


@pytest.mark.parametrize(
    "bad_sql",
    [
        "DELETE FROM sales_records",
        "DROP TABLE sales_records",
        "UPDATE sales_records SET revenue = 0",
        "SELECT * FROM users",
        "SELECT 1; SELECT 2",
        "SELECT pg_sleep(10)",
        "WITH x AS (DELETE FROM sales_records RETURNING *) SELECT * FROM x",
        "",
    ],
)
def test_unsafe_sql_is_rejected(bad_sql):
    with pytest.raises(SQLRejected):
        validate_sql(bad_sql)
