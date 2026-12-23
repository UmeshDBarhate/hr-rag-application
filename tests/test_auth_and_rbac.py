"""Tests for authentication and role-based access control (RBAC)."""

from tests.conftest import login_token


def test_health_check(client):
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}


def test_cors_preflight_allows_configured_origin(client):
    resp = client.options(
        "/health",
        headers={
            "Origin": "http://localhost:3000",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert resp.status_code == 200
    assert resp.headers.get("access-control-allow-origin") == "http://localhost:3000"


def test_login_success_and_invalid_password(client):
    ok = client.post("/auth/token", data={"username": "hr_admin", "password": "password123"})
    assert ok.status_code == 200
    body = ok.json()
    assert body["role"] == "hr"
    assert "access_token" in body

    bad = client.post("/auth/token", data={"username": "hr_admin", "password": "wrong"})
    assert bad.status_code == 401


def test_hr_only_endpoints_blocked_for_employee_and_manager(client):
    emp_token = login_token(client, "emp_rahul")
    mgr_token = login_token(client, "mgr_eng")

    for token in (emp_token, mgr_token):
        headers = {"Authorization": f"Bearer {token}"}
        assert client.get("/users", headers=headers).status_code == 403
        assert client.get("/departments", headers=headers).status_code == 403
        assert client.get("/documents", headers=headers).status_code == 403


def test_hr_can_create_department_and_user(client):
    hr_token = login_token(client, "hr_admin")
    headers = {"Authorization": f"Bearer {hr_token}"}

    dept_resp = client.post(
        "/departments",
        json={"code": "FIN", "name": "Finance"},
        headers=headers,
    )
    assert dept_resp.status_code == 201
    assert dept_resp.json()["code"] == "FIN"

    user_resp = client.post(
        "/users",
        json={
            "employee_id": "EMP201",
            "username": "emp_neha",
            "email": "neha@test.local",
            "full_name": "Neha Gupta",
            "password": "password123",
            "role": "employee",
            "department_code": "FIN",
        },
        headers=headers,
    )
    assert user_resp.status_code == 201
    assert user_resp.json()["department_code"] == "FIN"
