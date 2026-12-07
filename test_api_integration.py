"""End-to-end API tests against a real PostgreSQL database.

These run only when NEXUS_INTEGRATION=1 is set and DATABASE_URL, READONLY_DATABASE_URL,
JWT_SECRET point at a database that has already been set up with scripts/init_db.py.

The LLM calls are replaced with deterministic fakes, so no API key is needed.
"""
import hashlib
import math
import os
from pathlib import Path

import pytest

pytestmark = pytest.mark.skipif(
    os.environ.get("NEXUS_INTEGRATION") != "1",
    reason="Set NEXUS_INTEGRATION=1 with a initialised database to run API tests",
)

ROOT = Path(__file__).resolve().parents[1]
SAMPLE_CSV = ROOT / "sample_data" / "sales_sample.csv"
EMBED_DIM = 1536


def fake_embed(texts):
    vectors = []
    for text in texts:
        vec = [0.0] * EMBED_DIM
        for word in text.lower().split():
            index = int(hashlib.md5(word.encode()).hexdigest(), 16) % EMBED_DIM
            vec[index] += 1.0
        norm = math.sqrt(sum(v * v for v in vec)) or 1.0
        vectors.append([v / norm for v in vec])
    return vectors


def fake_chat(messages):
    system = messages[0]["content"]
    if "PostgreSQL SELECT" in system:
        return "```sql\nSELECT region, SUM(revenue) AS revenue FROM sales_records GROUP BY region ORDER BY revenue DESC\n```"
    return "The refund policy allows returns within 30 days [1]."


def minimal_pdf(text: str) -> bytes:
    stream = f"BT /F1 12 Tf 40 700 Td ({text}) Tj ET".encode()
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R "
        b"/Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out = b"%PDF-1.4\n"
    offsets = []
    for i, obj in enumerate(objects, start=1):
        offsets.append(len(out))
        out += f"{i} 0 obj\n".encode() + obj + b"\nendobj\n"
    xref_at = len(out)
    out += f"xref\n0 {len(objects) + 1}\n".encode()
    out += b"0000000000 65535 f \n"
    for offset in offsets:
        out += f"{offset:010d} 00000 n \n".encode()
    out += (
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\n"
        f"startxref\n{xref_at}\n%%EOF\n"
    ).encode()
    return out


@pytest.fixture(scope="module")
def client(monkeypatch_module):
    from fastapi.testclient import TestClient

    import app.services.rag as rag
    import app.services.text_to_sql as text_to_sql
    from app.main import app

    monkeypatch_module.setattr(rag, "embed", fake_embed)
    monkeypatch_module.setattr(rag, "chat", fake_chat)
    monkeypatch_module.setattr(text_to_sql, "chat", fake_chat)
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture(scope="module")
def monkeypatch_module():
    from _pytest.monkeypatch import MonkeyPatch

    mp = MonkeyPatch()
    yield mp
    mp.undo()


@pytest.fixture(scope="module")
def tenants(client):
    import uuid

    suffix = uuid.uuid4().hex[:8]
    a = client.post(
        "/api/auth/register",
        json={"tenant_name": "Acme Co", "email": f"admin-a-{suffix}@test.dev", "password": "password123"},
    ).json()
    b = client.post(
        "/api/auth/register",
        json={"tenant_name": "Beta Ltd", "email": f"admin-b-{suffix}@test.dev", "password": "password123"},
    ).json()
    return {
        "a": {"Authorization": f"Bearer {a['access_token']}"},
        "b": {"Authorization": f"Bearer {b['access_token']}"},
        "suffix": suffix,
    }


def test_upload_and_summary(client, tenants):
    with SAMPLE_CSV.open("rb") as f:
        report = client.post(
            "/api/data/upload", headers=tenants["a"], files={"file": ("sales.csv", f, "text/csv")}
        ).json()
    assert report["loaded_rows"] == 730
    assert report["rejected_rows"] == 0

    summary = client.get("/api/analytics/summary", headers=tenants["a"]).json()
    assert summary["orders"] == 730
    assert summary["customers"] == 40


def test_tenants_cannot_see_each_others_data(client, tenants):
    summary_b = client.get("/api/analytics/summary", headers=tenants["b"]).json()
    assert summary_b["orders"] == 0

    raw = client.post(
        "/api/query", headers=tenants["b"], json={"sql": "SELECT COUNT(*) AS n FROM sales_records"}
    ).json()
    assert raw["rows"] == [[0]]


def test_forecast_and_churn_return_results(client, tenants):
    forecast = client.get("/api/analytics/forecast", headers=tenants["a"]).json()
    assert len(forecast["history"]) == 6
    assert len(forecast["forecast"]) == 3

    churn = client.get("/api/analytics/churn", headers=tenants["a"]).json()
    assert churn["method"] in {"logistic_regression", "recency_heuristic"}
    assert len(churn["customers"]) > 0


def test_question_is_translated_and_run_scoped_to_tenant(client, tenants):
    result_a = client.post(
        "/api/query", headers=tenants["a"], json={"question": "Revenue by region?"}
    ).json()
    assert result_a["columns"] == ["region", "revenue"]
    assert len(result_a["rows"]) == 4

    result_b = client.post(
        "/api/query", headers=tenants["b"], json={"question": "Revenue by region?"}
    ).json()
    assert result_b["rows"] == []


def test_unsafe_sql_is_rejected(client, tenants):
    response = client.post("/api/query", headers=tenants["a"], json={"sql": "DELETE FROM sales_records"})
    assert response.status_code == 400

    response = client.post("/api/query", headers=tenants["a"], json={"sql": "SELECT email FROM users"})
    assert response.status_code == 400


def test_document_chat_is_isolated_per_tenant(client, tenants):
    pdf = minimal_pdf("Refund policy: returns are accepted within 30 days of purchase.")
    upload = client.post(
        "/api/documents", headers=tenants["a"], files={"file": ("policy.pdf", pdf, "application/pdf")}
    )
    assert upload.status_code == 201, upload.text

    answer_a = client.post(
        "/api/documents/ask", headers=tenants["a"], json={"question": "What is the refund policy?"}
    ).json()
    assert answer_a["sources"][0]["filename"] == "policy.pdf"

    answer_b = client.post(
        "/api/documents/ask", headers=tenants["b"], json={"question": "What is the refund policy?"}
    ).json()
    assert answer_b["sources"] == []


def test_viewer_cannot_upload(client, tenants):
    client.post(
        "/api/auth/users",
        headers=tenants["a"],
        json={"email": f"viewer-{tenants['suffix']}@test.dev", "password": "password123", "role": "viewer"},
    )
    token = client.post(
        "/api/auth/login",
        json={"email": f"viewer-{tenants['suffix']}@test.dev", "password": "password123"},
    ).json()["access_token"]

    response = client.post(
        "/api/data/upload",
        headers={"Authorization": f"Bearer {token}"},
        files={"file": ("x.csv", b"a,b\n1,2\n", "text/csv")},
    )
    assert response.status_code == 403
