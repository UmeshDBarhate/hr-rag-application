"""Tests for chat sessions, follow-up history, and per-user chat isolation."""

from tests.conftest import login_token


def test_chat_session_followup_and_user_isolation(client, monkeypatch):
    seen_histories = []

    def _fake_ask(question, user, top_k=5, chat_history=None):
        seen_histories.append(list(chat_history or []))
        return {
            "answer": f"Answer to: {question}",
            "sources": [{"source": "leave.docx", "version": 1, "locator": "s1", "doc_type": "policy"}],
        }

    monkeypatch.setattr("app.main.ask_hr_question", _fake_ask)

    emp_token = login_token(client, "emp_rahul")
    emp_headers = {"Authorization": f"Bearer {emp_token}"}

    # First question creates a new session
    r1 = client.post("/ask", json={"question": "How many annual leaves do I get?"}, headers=emp_headers)
    assert r1.status_code == 200
    session_id = r1.json()["session_id"]
    assert seen_histories[0] == []

    # Follow-up question in the same session receives prior history
    r2 = client.post(
        "/ask",
        json={"question": "And how many can I carry forward?", "session_id": session_id},
        headers=emp_headers,
    )
    assert r2.status_code == 200
    assert r2.json()["session_id"] == session_id
    assert len(seen_histories[1]) == 2
    assert seen_histories[1][0]["role"] == "user"
    assert seen_histories[1][1]["role"] == "assistant"

    # List and read own chat session
    list_resp = client.get("/chats", headers=emp_headers)
    assert list_resp.status_code == 200
    assert len(list_resp.json()) == 1

    detail_resp = client.get(f"/chats/{session_id}", headers=emp_headers)
    assert detail_resp.status_code == 200
    assert len(detail_resp.json()["messages"]) == 4

    # Another user cannot read or continue Rahul's chat session
    mgr_token = login_token(client, "mgr_eng")
    mgr_headers = {"Authorization": f"Bearer {mgr_token}"}
    assert client.get(f"/chats/{session_id}", headers=mgr_headers).status_code == 404
    assert (
        client.post(
            "/ask",
            json={"question": "Follow up", "session_id": session_id},
            headers=mgr_headers,
        ).status_code
        == 404
    )
