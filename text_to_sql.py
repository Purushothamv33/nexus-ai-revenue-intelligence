"""Turns plain-English questions into SQL and runs it safely for one tenant.

Safety layers, in order:
1. sqlglot parses the query and allows only a single SELECT.
2. Only allow-listed tables may be referenced; dangerous functions are blocked.
3. The query is wrapped with a row limit.
4. It runs on a read-only database role, inside a transaction with a statement
   timeout, and with app.tenant_id set so Row-Level Security limits rows to the tenant.
"""
import sqlglot
from sqlglot import exp
from sqlglot.errors import ParseError

from app.config import get_settings
from app.db import readonly_engine
from app.services.llm import chat

ALLOWED_TABLES = {"sales_records"}
BLOCKED_FUNCTIONS = {
    "pg_sleep",
    "pg_read_file",
    "pg_ls_dir",
    "pg_terminate_backend",
    "dblink",
    "lo_import",
    "lo_export",
}
WRITE_NODES = (exp.Insert, exp.Update, exp.Delete, exp.Drop, exp.Create, exp.Alter, exp.Command)

SCHEMA = """Table sales_records (
  id integer,
  order_id text,
  order_date date,
  customer_id text,
  region text,
  product text,
  quantity integer,
  unit_price numeric,
  revenue numeric
)"""


class SQLRejected(ValueError):
    """The generated or submitted SQL broke a safety rule."""


def validate_sql(sql: str) -> str:
    """Return the safe, row-limited version of `sql` or raise SQLRejected."""
    cleaned = sql.strip().rstrip(";").strip()
    if not cleaned:
        raise SQLRejected("The query is empty.")

    try:
        statements = [s for s in sqlglot.parse(cleaned, read="postgres") if s is not None]
    except ParseError as exc:
        raise SQLRejected("The SQL could not be parsed.") from exc

    if len(statements) != 1:
        raise SQLRejected("Exactly one SQL statement is allowed.")

    tree = statements[0]
    if not isinstance(tree, (exp.Select, exp.Union)):
        raise SQLRejected("Only SELECT queries are allowed.")

    if any(tree.find_all(*WRITE_NODES)):
        raise SQLRejected("Write operations are not allowed.")

    cte_names = {cte.alias_or_name for cte in tree.find_all(exp.CTE)}
    for table in tree.find_all(exp.Table):
        if table.name not in ALLOWED_TABLES and table.name not in cte_names:
            raise SQLRejected(f"Table not allowed: {table.name}")

    for func in tree.find_all(exp.Anonymous):
        if func.name.lower() in BLOCKED_FUNCTIONS:
            raise SQLRejected(f"Function not allowed: {func.name}")

    limit = get_settings().sql_row_limit
    return f"SELECT * FROM (\n{cleaned}\n) AS limited_query LIMIT {limit}"


def _strip_code_fences(text: str) -> str:
    text = text.strip()
    if text.startswith("```"):
        text = text.split("\n", 1)[1] if "\n" in text else ""
        text = text.rsplit("```", 1)[0]
    return text.strip()


def generate_sql(question: str) -> str:
    raw = chat(
        [
            {
                "role": "system",
                "content": (
                    "You translate business questions into one PostgreSQL SELECT statement.\n"
                    f"Use only this schema:\n{SCHEMA}\n"
                    "Return only the SQL, with no markdown and no explanation. "
                    "Do not add tenant filters; they are applied automatically."
                ),
            },
            {"role": "user", "content": question},
        ]
    )
    return _strip_code_fences(raw)


def run_for_tenant(tenant_id: int, sql: str) -> dict:
    safe_sql = validate_sql(sql)
    timeout_ms = get_settings().sql_timeout_ms

    with readonly_engine.connect() as conn:
        with conn.begin():
            conn.exec_driver_sql("SELECT set_config('app.tenant_id', %s, true)", (str(tenant_id),))
            conn.exec_driver_sql("SELECT set_config('statement_timeout', %s, true)", (str(timeout_ms),))
            result = conn.exec_driver_sql(safe_sql)
            columns = list(result.keys())
            rows = [list(row) for row in result.fetchall()]

    return {"sql": safe_sql, "columns": columns, "rows": rows}
