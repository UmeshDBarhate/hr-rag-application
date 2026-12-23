"""Shared pytest fixtures using an isolated in-memory SQLite database."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.auth import hash_password
from app.database import Base, get_db
from app.main import app
from app.models import Department, UserRecord


@pytest.fixture()
def db_session():
    """Create a fresh in-memory SQLite DB with seeded departments and users per test."""
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)

    session = TestingSessionLocal()
    hr_dept = Department(code="HR", name="Human Resources")
    eng_dept = Department(code="ENG", name="Engineering")
    session.add_all([hr_dept, eng_dept])
    session.commit()
    session.refresh(hr_dept)
    session.refresh(eng_dept)

    hr_user = UserRecord(
        employee_id="EMP001",
        username="hr_admin",
        email="hr@test.local",
        full_name="HR Admin",
        password_hash=hash_password("password123"),
        role="hr",
        department_id=hr_dept.id,
        is_active=True,
    )
    mgr_user = UserRecord(
        employee_id="EMP002",
        username="mgr_eng",
        email="mgr@test.local",
        full_name="Eng Manager",
        password_hash=hash_password("password123"),
        role="manager",
        department_id=eng_dept.id,
        is_active=True,
    )
    emp_user = UserRecord(
        employee_id="EMP101",
        username="emp_rahul",
        email="rahul@test.local",
        full_name="Rahul Sharma",
        password_hash=hash_password("password123"),
        role="employee",
        department_id=eng_dept.id,
        is_active=True,
    )
    session.add_all([hr_user, mgr_user, emp_user])
    session.commit()

    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=engine)


@pytest.fixture()
def client(db_session):
    """Return a FastAPI TestClient wired to the isolated test DB session."""

    def _override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = _override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def login_token(client: TestClient, username: str, password: str = "password123") -> str:
    """Helper to fetch a JWT Bearer token for a test user."""
    resp = client.post("/auth/token", data={"username": username, "password": password})
    assert resp.status_code == 200, resp.text
    return resp.json()["access_token"]
