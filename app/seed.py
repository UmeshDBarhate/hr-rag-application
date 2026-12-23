"""Idempotent initial database seed for default departments and HR admin."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth import hash_password
from app.database import SessionLocal
from app.models import Department, UserRecord


def seed_initial_data() -> None:
    """Seed default departments and an initial HR admin if the users table is empty."""
    db: Session = SessionLocal()
    try:
        default_departments = [
            ("HR", "Human Resources"),
            ("ENG", "Engineering"),
            ("SALES", "Sales"),
        ]
        for code, name in default_departments:
            exists = db.scalar(select(Department).where(Department.code == code))
            if not exists:
                db.add(Department(code=code, name=name))
        db.commit()

        any_user = db.scalar(select(UserRecord).limit(1))
        if not any_user:
            hr_dept = db.scalar(select(Department).where(Department.code == "HR"))
            if hr_dept:
                db.add(
                    UserRecord(
                        employee_id="EMP001",
                        username="hr_admin",
                        email="hr_admin@company.local",
                        full_name="HR Admin",
                        password_hash=hash_password("password123"),
                        role="hr",
                        department_id=hr_dept.id,
                        is_active=True,
                    )
                )
                db.commit()
    finally:
        db.close()
