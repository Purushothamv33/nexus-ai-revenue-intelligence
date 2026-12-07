"""One-time database setup: pgvector, tables, tenant isolation, and the read-only role.

Usage (from the project root, with .env filled in):
    python scripts/init_db.py

Safe to run more than once.
"""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import models  # noqa: E402,F401  (registers the tables on Base)
from app.config import get_settings  # noqa: E402
from app.db import Base, engine  # noqa: E402


TENANT_TABLES = ["sales_records", "documents", "document_chunks"]


def _quote_literal(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def _quote_ident(value: str) -> str:
    return '"' + value.replace('"', '""') + '"'


def main() -> None:
    readonly_password = os.environ.get("READONLY_DB_PASSWORD") or ""
    if not readonly_password:
        sys.exit("READONLY_DB_PASSWORD must be set in .env before running init_db.py")

    get_settings()  # fail fast if configuration is invalid

    with engine.begin() as conn:
        conn.exec_driver_sql("CREATE EXTENSION IF NOT EXISTS vector")

    Base.metadata.create_all(engine)
    print("Tables ready.")

    with engine.begin() as conn:
        # Row-Level Security: the read-only role can only see rows for the tenant
        # set in app.tenant_id for the current transaction. The owner role used by
        # the app is not forced through RLS, so ETL writes are unaffected.
        for table in TENANT_TABLES:
            conn.exec_driver_sql(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
            conn.exec_driver_sql(f"DROP POLICY IF EXISTS tenant_isolation ON {table}")
            conn.exec_driver_sql(
                f"CREATE POLICY tenant_isolation ON {table} "
                "USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::int)"
            )
        print("Row-Level Security policies ready on: " + ", ".join(TENANT_TABLES))

    with engine.begin() as conn:
        db_name = conn.exec_driver_sql("SELECT current_database()").scalar_one()
        role_exists = conn.exec_driver_sql(
            "SELECT 1 FROM pg_roles WHERE rolname = 'nexus_readonly'"
        ).scalar()
        verb = "ALTER" if role_exists else "CREATE"
        conn.exec_driver_sql(
            f"{verb} ROLE nexus_readonly LOGIN PASSWORD {_quote_literal(readonly_password)}"
        )
        conn.exec_driver_sql(f"GRANT CONNECT ON DATABASE {_quote_ident(db_name)} TO nexus_readonly")
        conn.exec_driver_sql("GRANT USAGE ON SCHEMA public TO nexus_readonly")
        conn.exec_driver_sql("GRANT SELECT ON sales_records TO nexus_readonly")
        print("Read-only role nexus_readonly ready (SELECT on sales_records only).")


if __name__ == "__main__":
    main()
