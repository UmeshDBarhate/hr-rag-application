# HR RAG Application

A role-based HR Knowledge & Attendance RAG (Retrieval-Augmented Generation) application built with **FastAPI**, **LangChain**, **Google Gemini**, **ChromaDB**, **PostgreSQL**, and **React (Vite)**.

## Key Features

- **Role-Based Access Control (RBAC):** JWT authentication with `hr`, `manager`, and `employee` roles enforced at the vector-filter and API levels.
- **Multi-Format Document Ingestion:** Supports **PDF**, **DOCX**, and **Excel (`.xlsx` / `.xls`)** files with row-wise structured indexing for attendance sheets.
- **Hybrid Retrieval (Semantic + BM25 + RRF):** Combines ChromaDB semantic search and role-filtered BM25 keyword search using Reciprocal Rank Fusion.
- **Document Versioning & Audit History:** Tracks `doc_key`, `version`, `file_hash`, `is_active`, `replaced_at`, and `uploaded_by` in PostgreSQL while archiving older chunks (`is_latest: false`) in ChromaDB.
- **Chat History & Follow-up Support:** Persists per-user chat sessions and rewrites follow-up questions using recent conversation context.
- **React Corporate UI:** Light-mode portal (`frontend/`) with chat workspace, citations, HR document upload/version history, and user/department management.

## Project Structure

```text
.
├── .agents/                 # Shared workspace hooks, scripts, skills, and rules
├── app/
│   ├── __init__.py
│   ├── auth.py              # JWT & bcrypt authentication + RBAC dependencies
│   ├── config.py            # Environment settings (Pydantic Settings)
│   ├── database.py          # SQLAlchemy engine, session, and schema helper
│   ├── ingestion.py         # PDF, DOCX, Excel loaders + Chroma indexing
│   ├── main.py              # FastAPI routes and lifespan startup
│   ├── models.py            # PostgreSQL ORM models
│   ├── rag.py               # Role-filtered Hybrid RAG + follow-up rewriting
│   ├── seed.py              # Initial departments and HR admin seed
│   └── vectorstore.py       # ChromaDB & Gemini embeddings factory
├── data/                    # Sample HR documents
├── frontend/                # React (Vite) corporate UI
│   ├── src/
│   │   ├── api/client.js
│   │   ├── components/
│   │   ├── context/AuthContext.jsx
│   │   ├── pages/LoginPage.jsx
│   │   ├── App.jsx
│   │   ├── index.css
│   │   └── main.jsx
│   ├── .env.example
│   ├── index.html
│   ├── package.json
│   └── vite.config.js
├── tests/                   # Automated pytest suite
├── .env.example             # Backend environment variable template
├── .gitignore
├── AGENTS.md                # Shared AI guardrails and repository rules
├── CLAUDE.md                # Points Claude-based tools to AGENTS.md
└── requirements.txt         # Python dependencies
```

## Setup & Run

### 1. Backend (FastAPI + PostgreSQL)

1. Create and activate a Python virtual environment, then install dependencies:

   ```bash
   python -m venv .venv
   # Windows: .venv\Scripts\activate
   pip install -r requirements.txt
   ```

2. Create a PostgreSQL database (e.g. `hr_rag`):

   ```sql
   CREATE DATABASE hr_rag;
   ```

3. Copy `.env.example` to `.env` and fill in your `GOOGLE_API_KEY`, `JWT_SECRET_KEY`, and `DATABASE_URL`.

4. Start the FastAPI server:

   ```bash
   uvicorn app.main:app --reload
   ```

   - Swagger UI: `http://127.0.0.1:8000/docs`
   - Initial seeded HR login (when `users` table is empty): `hr_admin` / `password123` *(change in production)*.

### 2. Frontend (React + Vite)

1. Navigate to `frontend/` and install packages:

   ```bash
   cd frontend
   npm install
   ```

2. Optionally copy `frontend/.env.example` to `frontend/.env` if your backend runs on a custom URL.

3. Start the dev server:

   ```bash
   npm run dev
   ```

   - UI URL: `http://localhost:5173`

## Running Tests

Run the automated test suite (uses an isolated in-memory SQLite DB and mocked vector store):

```bash
pytest -v
```

## Main API Endpoints

| Method | Endpoint | Access | Purpose |
| :--- | :--- | :--- | :--- |
| `GET` | `/health` | Public | Server health check |
| `POST` | `/auth/token` | Public | Issue JWT access token |
| `GET` | `/auth/me` | Authenticated | Get current user profile |
| `POST` / `GET` | `/departments` | `hr` | Create and list departments |
| `POST` / `GET` | `/users` | `hr` | Create and list users |
| `POST` | `/ingest` | `hr` | Upload and version HR documents |
| `GET` | `/documents` | `hr` | View active and archived document history |
| `POST` | `/ask` | Authenticated | Ask HR/attendance questions with role filtering |
| `GET` | `/chats`, `/chats/{id}` | Authenticated | List and view own chat sessions |
