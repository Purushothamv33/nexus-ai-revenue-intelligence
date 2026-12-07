
# nexus-ai-revenue-intelligence# NexusAI: Multi-Tenant Business Intelligence & AI Operations Platform

End-to-end B2B analytics and AI web platform. Companies ingest raw sales data, forecast revenue and churn, query their database in plain English, and chat with a private AI assistant trained on their own documents, all inside a role-based web portal.

Built by Purushotham.

## Overview

NexusAI is a multi-tenant web application for growing businesses that need to centralize operations and automate decisions. Each tenant's data, models, and documents are isolated from every other tenant.

- **Ingest:** Upload a CSV of sales orders. The ETL step validates each row, rejects bad ones with reasons, and loads the rest into PostgreSQL.
- **Predict:** A trend model forecasts monthly revenue, and a classifier scores customers for churn risk.
- **Ask:** A guarded Text-to-SQL engine turns plain-English questions into a single read-only SELECT and shows the results.
- **Answer:** A RAG assistant answers questions from uploaded PDFs and cites the source chunks.
- **Manage:** Role-based access control (admin, analyst, viewer) governs who can upload data, run queries, and manage users.

## Key Features

| Area | Capability |
|------|-----------|
| Multi-tenancy | Tenant-scoped data, users, and document vectors; Row-Level Security on sales data |
| Role-based access | Admin, analyst, and viewer roles enforced on every endpoint |
| Data pipeline | CSV validation with per-check rejection counts and a load report |
| Analytics | Summary KPIs, revenue forecast, and customer churn ranking |
| Text-to-SQL | Plain-English questions, SELECT-only validation, table allow-list, row limit, timeout, read-only role |
| Document AI | PDF ingestion, pgvector similarity search, and cited answers |
| Portal | Single-page web UI with no build step |

## Architecture

```mermaid
flowchart LR
    U[Tenant users<br/>role-based access] --> FE[Web portal]
    FE --> API[FastAPI backend]
    API --> ETL[ETL pipeline<br/>CSV validation and load]
    ETL --> PG[(PostgreSQL)]
    API --> ML[Forecast and churn models]
    ML --> PG
    API --> NL[Guarded Text-to-SQL]
    NL -->|read-only role, RLS by tenant| PG
    API --> RAG[RAG assistant]
    RAG --> VEC[(pgvector<br/>document chunks)]
```

### Text-to-SQL safety layers

1. **Parse:** sqlglot parses the query. Only one `SELECT` (or `UNION`/CTE over `SELECT`) is accepted.
2. **Allow-list:** only `sales_records` may be referenced. Known dangerous functions are blocked.
3. **Row limit:** the query is wrapped with a `LIMIT`.
4. **Database enforcement:** it runs on a read-only role, inside a transaction with a statement timeout, and with `app.tenant_id` set so Row-Level Security returns only that tenant's rows.

## Tech Stack

- **Backend:** Python 3.12, FastAPI, SQLAlchemy 2, Pydantic Settings
- **Database:** PostgreSQL 16 with pgvector
- **Data and ML:** pandas, NumPy, scikit-learn (linear trend, logistic regression)
- **AI:** Any OpenAI-compatible chat and embeddings API, sqlglot for SQL validation, pypdf for ingestion
- **Frontend:** HTML, CSS, and vanilla JavaScript
- **Tooling:** pytest, Docker, Docker Compose

## Project Structure

```
app/
  main.py                FastAPI app, routers, error handlers, static portal
  config.py              Settings loaded from environment variables
  db.py                  Owner and read-only engines, session dependency
  models.py              Tenant, User, SalesRecord, Document, DocumentChunk
  security.py            Password hashing, JWT tokens, role dependencies
  routers/               auth, data, analytics, query, documents
  services/
    etl.py               CSV validation and loading
    forecast.py          Revenue trend and churn scoring
    text_to_sql.py       SQL validation and tenant-scoped execution
    rag.py               PDF chunking, embeddings, grounded answers
    llm.py               OpenAI-compatible client
  static/                Web portal (index.html, app.js, style.css)
scripts/init_db.py       One-time database setup (extension, tables, RLS, read-only role)
sample_data/             Demo sales CSV (730 orders, June to November 2026)
tests/                   Unit tests and API integration tests (needs NEXUS_INTEGRATION=1)
.github/workflows/ci.yml CI: runs setup and both test sets against Postgres with pgvector
```

## Getting Started

### Option A: Docker (recommended)

```bash
git clone https://github.com/Purushothamv33/nexus-ai-revenue-intelligence.git
cd nexus-ai-revenue-intelligence

cp .env.example .env             # set JWT_SECRET, READONLY_DB_PASSWORD, and LLM_API_KEY
docker compose up -d db
docker compose run --rm app python scripts/init_db.py
docker compose up app
```

Open `http://localhost:8000`.

### Option B: Local Python

Requires Python 3.12+ and a PostgreSQL 15+ server with the `pgvector` extension available.

```bash
git clone https://github.com/Purushothamv33/nexus-ai-revenue-intelligence.git
cd nexus-ai-revenue-intelligence

python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt

cp .env.example .env             # then fill in the values below
python scripts/init_db.py
uvicorn app.main:app --reload
```

Open `http://127.0.0.1:8000` for the portal and `http://127.0.0.1:8000/docs` for the interactive API docs.

### Environment Variables

| Variable | Description |
|----------|-------------|
| `DATABASE_URL` | Owner connection string used by the application |
| `READONLY_DB_PASSWORD` | Password for the `nexus_readonly` role created by `init_db.py` |
| `READONLY_DATABASE_URL` | Connection string for the read-only role, used by Text-to-SQL |
| `JWT_SECRET` | Long random string used to sign login tokens |
| `LLM_API_KEY` | API key for the LLM provider. Leave empty to disable Text-to-SQL and document chat |
| `LLM_BASE_URL` | OpenAI-compatible base URL (default: OpenAI) |
| `LLM_MODEL` / `EMBEDDING_MODEL` | Model names for chat and embeddings |
| `SQL_ROW_LIMIT` / `SQL_TIMEOUT_MS` | Row cap and timeout for AI-generated queries |
| `MAX_UPLOAD_MB` | Maximum upload size for CSV and PDF files |

## Usage

1. **Create a workspace.** Use "Create a new workspace" on the sign-in screen. The first account is the admin.
2. **Upload sales data.** Upload `sample_data/sales_sample.csv` to try it. The response reports rows loaded, rows rejected, and the reason for each failed check.
3. **View analytics.** Run the summary, the revenue forecast, or the churn ranking.
4. **Ask a question.** For example, "Which region earned the most revenue?" The generated SQL is shown above the results.
5. **Chat with documents.** Upload a PDF, then ask a question. Answers cite chunk numbers.
6. **Add team members.** Admins can create analyst or viewer accounts.

### CSV format

| Column | Type | Notes |
|--------|------|-------|
| `order_id` | text | Required |
| `order_date` | date | Required, for example `2026-06-14` |
| `customer_id` | text | Required |
| `region` | text | Required |
| `product` | text | Required |
| `quantity` | integer | Required, must be greater than 0 |
| `unit_price` | number | Required, must be 0 or greater |

`revenue` is calculated as `quantity × unit_price`.

### API overview

| Method | Path | Roles | Purpose |
|--------|------|-------|---------|
| POST | `/api/auth/register` | Public | Create a workspace and admin |
| POST | `/api/auth/login` | Public | Get a token |
| POST | `/api/auth/users` | Admin | Add a team member |
| POST | `/api/data/upload` | Admin, analyst | Upload and load sales CSV |
| GET | `/api/analytics/summary` | All | KPIs and revenue by region |
| GET | `/api/analytics/forecast` | All | Monthly history and 3-month trend forecast |
| GET | `/api/analytics/churn` | All | Customers ranked by churn risk |
| POST | `/api/query` | Admin, analyst | Ask a question, or run validated SQL |
| POST | `/api/documents` | Admin, analyst | Upload a PDF |
| GET | `/api/documents` | All | List uploaded documents |
| POST | `/api/documents/ask` | All | Ask a question across documents |

## Testing

```bash
pytest                       # unit tests: CSV validation, SQL safety, secrets, password hashing
```

Integration tests run the full API against a real PostgreSQL database. They need the database set up with `scripts/init_db.py`, and they replace the LLM calls with deterministic fakes, so no API key is needed:

```bash
NEXUS_INTEGRATION=1 pytest -v
```

They cover upload and summary, tenant isolation in both the API and the read-only SQL path, forecast and churn output, question-to-SQL translation, rejection of unsafe SQL, document chat isolation, and role enforcement.

GitHub Actions runs both sets on every push and pull request (see `.github/workflows/ci.yml`).

## Design Notes

- **Churn model:** customers are labelled using a historical cutoff. Features are computed before the cutoff, and the label is whether the customer bought again after it. With too little history, the model falls back to a recency heuristic and reports which method it used.
- **Forecast:** a linear trend over monthly revenue. It is deliberately simple and reports itself as directional. It can be replaced with a seasonal model once there is a longer history.
- **Tenant isolation has two layers.** The application filters every query by `tenant_id`. The read-only role used for AI-generated SQL also has Row-Level Security policies on `sales_records`, `documents`, and `document_chunks`, keyed to the tenant set for each query. Superusers and table owners bypass RLS in PostgreSQL, so keep the read-only role a plain login role, and keep the application role from being a superuser in production.
- **Secrets:** the app refuses to start without a JWT secret of 32 or more characters that is not a placeholder. Generate one with `python -c "import secrets; print(secrets.token_urlsafe(48))"`.
- **Schema changes:** tables are created with `init_db.py`. Add Alembic migrations before the first production schema change.

## Roadmap

- [x] Multi-tenant auth and role-based access
- [x] CSV ETL with validation report
- [x] Revenue forecast and churn ranking
- [x] Guarded Text-to-SQL with read-only role and Row-Level Security
- [x] Document chat over PDFs with pgvector
- [ ] Alembic migrations
- [ ] Scheduled data syncs from external APIs
- [ ] Audit log for queries and uploads
- [ ] Seasonal forecasting and model evaluation metrics

## Topics

`data-science` `full-stack` `fastapi` `python` `postgresql` `pgvector` `machine-learning` `rag` `text-to-sql` `business-intelligence` `saas`

## Author

**Purushotham**: freelance web developer and AI automation specialist.

## License

MIT. See [LICENSE](LICENSE).
