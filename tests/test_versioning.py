"""Tests for document versioning, duplicate skipping, and HR document history."""

from io import BytesIO

import docx

from tests.conftest import login_token


def _make_docx_bytes(text: str) -> bytes:
    buf = BytesIO()
    d = docx.Document()
    d.add_paragraph(text)
    d.save(buf)
    return buf.getvalue()


def test_ingest_versioning_and_history(client, monkeypatch):
    # Mock vectorstore calls so test never hits external Gemini API or disk Chroma
    monkeypatch.setattr(
        "app.ingestion.get_vectorstore",
        lambda: type(
            "FakeVS",
            (),
            {
                "get": lambda self, **kwargs: {"ids": [], "metadatas": []},
                "add_documents": lambda self, **kwargs: None,
            },
        )(),
    )

    hr_token = login_token(client, "hr_admin")
    headers = {"Authorization": f"Bearer {hr_token}"}

    v1_bytes = _make_docx_bytes("Employees get 10 sick leaves per year.")
    r1 = client.post(
        "/ingest",
        files={"file": ("leave.docx", v1_bytes, "application/vnd.openxmlformats-officedocument.wordprocessingml.document")},
        data={"doc_type": "policy", "allowed_roles": "hr,manager,employee", "doc_key": "leave_policy"},
        headers=headers,
    )
    assert r1.status_code == 200
    assert r1.json()["status"] == "created"
    assert r1.json()["version"] == 1

    # Identical file should be skipped
    r_skip = client.post(
        "/ingest",
        files={"file": ("leave.docx", v1_bytes, "application/vnd.openxmlformats-officedocument.wordprocessingml.document")},
        data={"doc_type": "policy", "allowed_roles": "hr,manager,employee", "doc_key": "leave_policy"},
        headers=headers,
    )
    assert r_skip.status_code == 200
    assert r_skip.json()["status"] == "skipped"

    # Updated content should create v2 and archive v1
    v2_bytes = _make_docx_bytes("Employees get 12 sick leaves per year.")
    r2 = client.post(
        "/ingest",
        files={"file": ("leave_v2.docx", v2_bytes, "application/vnd.openxmlformats-officedocument.wordprocessingml.document")},
        data={"doc_type": "policy", "allowed_roles": "hr,manager,employee", "doc_key": "leave_policy"},
        headers=headers,
    )
    assert r2.status_code == 200
    assert r2.json()["status"] == "updated"
    assert r2.json()["version"] == 2

    docs_resp = client.get("/documents", headers=headers)
    assert docs_resp.status_code == 200
    docs = docs_resp.json()
    assert len(docs) == 2
    assert docs[0]["version"] == 2
    assert docs[0]["status"] == "active"
    assert docs[1]["version"] == 1
    assert docs[1]["status"] == "archived"
    assert docs[1]["replaced_at"] is not None
