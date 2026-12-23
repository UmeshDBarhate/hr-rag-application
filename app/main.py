"""FastAPI entrypoint for the Role-Based HR RAG Application."""

import json
from contextlib import asynccontextmanager
from datetime import datetime, timezone

from fastapi import Depends, FastAPI, File, Form, HTTPException, Query, UploadFile, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import OAuth2PasswordRequestForm
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.auth import (
    RoleType,
    User,
    authenticate_user,
    create_access_token,
    get_current_user,
    hash_password,
    require_hr_role,
)
from app.config import get_settings
from app.database import Base, engine, ensure_ingested_documents_schema, get_db
from app.ingestion import DocType, compute_file_hash, ingest_file
from app.models import ChatMessage, ChatSession, Department, IngestedDocument, UserRecord
from app.rag import ask_hr_question
from app.seed import seed_initial_data


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Create database tables, apply safe schema updates, and seed initial HR admin."""
    Base.metadata.create_all(bind=engine)
    ensure_ingested_documents_schema()
    seed_initial_data()
    yield


app = FastAPI(
    title="HR RAG Application",
    description="Role-based HR Document & Attendance RAG using FastAPI, LangChain, Gemini, ChromaDB, and PostgreSQL.",
    version="0.2.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=get_settings().cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class AskRequest(BaseModel):
    """Request body for asking an HR question."""

    question: str = Field(..., min_length=2, description="Question to ask about HR policies or employee data.")
    top_k: int = Field(default=5, ge=1, le=15, description="Number of chunks to retrieve.")
    session_id: int | None = Field(default=None, description="Optional chat session ID for follow-up questions.")


class DepartmentCreate(BaseModel):
    """Request body for creating a department."""

    code: str = Field(..., min_length=2, max_length=32, description="Short department code (e.g., ENG, SALES).")
    name: str = Field(..., min_length=2, max_length=120, description="Full department name.")


class UserCreate(BaseModel):
    """Request body for creating a new employee, manager, or HR user."""

    employee_id: str = Field(..., min_length=2, max_length=32)
    username: str = Field(..., min_length=3, max_length=64)
    email: str = Field(..., min_length=5, max_length=150)
    full_name: str = Field(..., min_length=2, max_length=120)
    password: str = Field(..., min_length=6)
    role: RoleType
    department_code: str = Field(..., min_length=2, max_length=32)
    manager_id: int | None = None


@app.get("/health", tags=["System"])
def health_check() -> dict:
    """Check if the API server is running."""
    return {"status": "ok"}


@app.post("/auth/token", tags=["Auth"])
def login_for_access_token(
    form_data: OAuth2PasswordRequestForm = Depends(),
    db: Session = Depends(get_db),
) -> dict:
    """Issue a JWT access token for Swagger UI Authorize button."""
    user = authenticate_user(db, form_data.username, form_data.password)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    token = create_access_token(user)
    return {
        "access_token": token,
        "token_type": "bearer",
        "role": user.role,
        "employee_id": user.employee_id,
        "team_id": user.team_id,
    }


@app.get("/auth/me", response_model=User, tags=["Auth"])
def read_current_user(current_user: User = Depends(get_current_user)) -> User:
    """Return the currently authenticated user's profile and role."""
    return current_user


@app.post("/departments", status_code=status.HTTP_201_CREATED, tags=["HR Admin"])
def create_department(
    payload: DepartmentCreate,
    db: Session = Depends(get_db),
    _hr_user: User = Depends(require_hr_role),
) -> dict:
    """Create a new department (HR role only)."""
    code = payload.code.strip().upper()
    existing = db.scalar(select(Department).where(Department.code == code))
    if existing:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"Department '{code}' already exists.")
    dept = Department(code=code, name=payload.name.strip())
    db.add(dept)
    db.commit()
    db.refresh(dept)
    return {"id": dept.id, "code": dept.code, "name": dept.name}


@app.get("/departments", tags=["HR Admin"])
def list_departments(
    db: Session = Depends(get_db),
    _hr_user: User = Depends(require_hr_role),
) -> list[dict]:
    """List all departments (HR role only)."""
    rows = db.scalars(select(Department).order_by(Department.id)).all()
    return [{"id": d.id, "code": d.code, "name": d.name} for d in rows]


@app.post("/users", status_code=status.HTTP_201_CREATED, tags=["HR Admin"])
def create_user(
    payload: UserCreate,
    db: Session = Depends(get_db),
    _hr_user: User = Depends(require_hr_role),
) -> dict:
    """Create a new user in PostgreSQL (HR role only)."""
    dept = db.scalar(select(Department).where(Department.code == payload.department_code.strip().upper()))
    if not dept:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Department '{payload.department_code}' not found.",
        )

    duplicate = db.scalar(
        select(UserRecord).where(
            (UserRecord.username == payload.username.strip())
            | (UserRecord.employee_id == payload.employee_id.strip())
            | (UserRecord.email == payload.email.strip())
        )
    )
    if duplicate:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="User with this username, employee_id, or email already exists.",
        )

    new_user = UserRecord(
        employee_id=payload.employee_id.strip(),
        username=payload.username.strip(),
        email=payload.email.strip(),
        full_name=payload.full_name.strip(),
        password_hash=hash_password(payload.password),
        role=payload.role,
        department_id=dept.id,
        manager_id=payload.manager_id,
        is_active=True,
    )
    db.add(new_user)
    db.commit()
    db.refresh(new_user)
    return {
        "id": new_user.id,
        "username": new_user.username,
        "employee_id": new_user.employee_id,
        "role": new_user.role,
        "department_code": dept.code,
    }


@app.get("/users", tags=["HR Admin"])
def list_users(
    db: Session = Depends(get_db),
    _hr_user: User = Depends(require_hr_role),
) -> list[dict]:
    """List all users with their department and role (HR role only)."""
    stmt = select(UserRecord).options(joinedload(UserRecord.department)).order_by(UserRecord.id)
    rows = db.scalars(stmt).all()
    return [
        {
            "id": u.id,
            "employee_id": u.employee_id,
            "username": u.username,
            "full_name": u.full_name,
            "email": u.email,
            "role": u.role,
            "department_code": u.department.code,
            "manager_id": u.manager_id,
            "is_active": u.is_active,
        }
        for u in rows
    ]


@app.post("/ingest", tags=["HR Ingestion"])
async def ingest_document(
    file: UploadFile = File(..., description="PDF, DOCX, or Excel (.xlsx/.xls) file."),
    doc_type: DocType = Form(..., description="Use 'policy' for general HR docs or 'employee_data' for attendance/employee records."),
    allowed_roles: str = Form(default="hr,manager,employee", description="Comma-separated roles allowed to view this document."),
    doc_key: str = Form(default="", description="Logical document key (e.g., 'leave_policy'). Defaults to filename."),
    default_employee_id: str = Form(default="", description="Optional fallback employee_id if not in Excel rows."),
    default_team_id: str = Form(default="", description="Optional fallback team_id if not in Excel rows."),
    db: Session = Depends(get_db),
    hr_user: User = Depends(require_hr_role),
) -> dict:
    """Upload, version, index into ChromaDB, and log uploader metadata in PostgreSQL (HR role only)."""
    content = await file.read()
    filename = file.filename or "uploaded_file"
    resolved_key = doc_key.strip() or filename
    file_hash = compute_file_hash(content)

    active_doc = db.scalar(
        select(IngestedDocument).where(
            IngestedDocument.doc_key == resolved_key,
            IngestedDocument.is_active.is_(True),
        )
    )
    if active_doc and active_doc.file_hash == file_hash:
        return {
            "status": "skipped",
            "message": "Identical document is already active.",
            "document_id": active_doc.id,
            "doc_key": active_doc.doc_key,
            "version": active_doc.version,
        }

    max_version = db.scalar(
        select(func.max(IngestedDocument.version)).where(IngestedDocument.doc_key == resolved_key)
    )
    new_version = (max_version or 0) + 1

    roles_list = [r.strip() for r in allowed_roles.split(",") if r.strip()]
    result = ingest_file(
        filename=filename,
        content=content,
        doc_type=doc_type,
        allowed_roles=roles_list,
        doc_key=resolved_key,
        version=new_version,
        default_employee_id=default_employee_id,
        default_team_id=default_team_id,
    )

    if active_doc:
        active_doc.is_active = False
        active_doc.replaced_at = datetime.now(timezone.utc)

    doc_record = IngestedDocument(
        doc_key=resolved_key,
        version=new_version,
        file_hash=file_hash,
        filename=result["filename"],
        doc_type=result["doc_type"],
        allowed_roles=",".join(roles_list),
        chunks_count=result["chunks_indexed"],
        is_active=True,
        uploaded_by=hr_user.id,
    )
    db.add(doc_record)
    db.commit()
    db.refresh(doc_record)

    return {
        "status": "updated" if active_doc else "created",
        **result,
        "document_id": doc_record.id,
        "uploaded_by": hr_user.username,
    }


@app.get("/documents", tags=["HR Ingestion"])
def list_ingested_documents(
    only_active: bool | None = Query(default=None, description="Filter by active (true) or archived (false) documents."),
    db: Session = Depends(get_db),
    _hr_user: User = Depends(require_hr_role),
) -> list[dict]:
    """List ingested documents with version, status, and uploader history (HR role only)."""
    stmt = (
        select(IngestedDocument)
        .options(joinedload(IngestedDocument.uploader))
        .order_by(IngestedDocument.doc_key, IngestedDocument.version.desc())
    )
    if only_active is not None:
        stmt = stmt.where(IngestedDocument.is_active.is_(only_active))

    rows = db.scalars(stmt).all()
    return [
        {
            "id": d.id,
            "doc_key": d.doc_key,
            "version": d.version,
            "status": "active" if d.is_active else "archived",
            "is_active": d.is_active,
            "filename": d.filename,
            "doc_type": d.doc_type,
            "allowed_roles": d.allowed_roles,
            "chunks_count": d.chunks_count,
            "uploaded_by_id": d.uploaded_by,
            "uploaded_by_username": d.uploader.username,
            "uploaded_by_name": d.uploader.full_name,
            "created_at": d.created_at,
            "replaced_at": d.replaced_at,
        }
        for d in rows
    ]


@app.post("/ask", tags=["HR RAG"])
def ask_question(
    payload: AskRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict:
    """Ask an HR or attendance question with role filtering and chat history support."""
    chat_session: ChatSession | None = None
    history: list[dict] = []

    if payload.session_id is not None:
        chat_session = db.scalar(
            select(ChatSession).where(
                ChatSession.id == payload.session_id,
                ChatSession.user_id == current_user.id,
            )
        )
        if not chat_session:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Chat session not found.",
            )
        recent_rows = db.scalars(
            select(ChatMessage)
            .where(ChatMessage.session_id == chat_session.id)
            .order_by(ChatMessage.id.desc())
            .limit(6)
        ).all()
        history = [{"role": m.role, "content": m.content} for m in reversed(recent_rows)]
    else:
        title = payload.question.strip()[:80]
        chat_session = ChatSession(user_id=current_user.id, title=title)
        db.add(chat_session)
        db.commit()
        db.refresh(chat_session)

    result = ask_hr_question(
        question=payload.question,
        user=current_user,
        top_k=payload.top_k,
        chat_history=history,
    )

    db.add(ChatMessage(session_id=chat_session.id, role="user", content=payload.question, sources_json="[]"))
    db.add(
        ChatMessage(
            session_id=chat_session.id,
            role="assistant",
            content=str(result["answer"]),
            sources_json=json.dumps(result["sources"]),
        )
    )
    chat_session.updated_at = datetime.now(timezone.utc)
    db.commit()

    return {
        "session_id": chat_session.id,
        **result,
    }


@app.get("/chats", tags=["HR RAG"])
def list_chat_sessions(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[dict]:
    """List the current user's chat sessions."""
    sessions = db.scalars(
        select(ChatSession)
        .where(ChatSession.user_id == current_user.id)
        .order_by(ChatSession.updated_at.desc())
    ).all()
    return [
        {
            "id": s.id,
            "title": s.title,
            "created_at": s.created_at,
            "updated_at": s.updated_at,
        }
        for s in sessions
    ]


@app.get("/chats/{session_id}", tags=["HR RAG"])
def get_chat_session(
    session_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict:
    """Return full message history for one of the current user's chat sessions."""
    chat_session = db.scalar(
        select(ChatSession)
        .options(joinedload(ChatSession.messages))
        .where(
            ChatSession.id == session_id,
            ChatSession.user_id == current_user.id,
        )
    )
    if not chat_session:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Chat session not found.",
        )
    return {
        "id": chat_session.id,
        "title": chat_session.title,
        "created_at": chat_session.created_at,
        "updated_at": chat_session.updated_at,
        "messages": [
            {
                "id": m.id,
                "role": m.role,
                "content": m.content,
                "sources": json.loads(m.sources_json or "[]"),
                "created_at": m.created_at,
            }
            for m in chat_session.messages
        ],
    }
