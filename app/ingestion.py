"""Document ingestion pipeline for PDF, DOCX, and Excel files."""

import hashlib
from io import BytesIO
from pathlib import Path
from typing import Literal

import docx
import pandas as pd
from fastapi import HTTPException, status
from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter
from pypdf import PdfReader

from app.vectorstore import get_vectorstore

DocType = Literal["policy", "employee_data"]

_TEXT_SPLITTER = RecursiveCharacterTextSplitter(
    chunk_size=800,
    chunk_overlap=150,
)


def _normalize_roles(allowed_roles: list[str]) -> dict[str, bool]:
    """Convert role list into boolean Chroma metadata flags."""
    cleaned = {r.strip().lower() for r in allowed_roles if r.strip()}
    return {
        "role_hr": True,  # HR always has access
        "role_manager": "manager" in cleaned,
        "role_employee": "employee" in cleaned,
    }


def compute_file_hash(content: bytes) -> str:
    """Return SHA-256 hex digest of uploaded file bytes."""
    return hashlib.sha256(content).hexdigest()


def _make_chunk_id(doc_key: str, version: int, locator: str, index: int) -> str:
    """Generate a deterministic ID per document version so old versions stay archived."""
    raw = f"{doc_key}|v{version}|{locator}|{index}".encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def _archive_previous_chunks(vectorstore, doc_key: str) -> None:
    """Mark previously active Chroma chunks for doc_key as is_latest=False."""
    existing = vectorstore.get(
        where={"$and": [{"doc_key": doc_key}, {"is_latest": True}]},
        include=["metadatas"],
    )
    ids = existing.get("ids") or []
    metadatas = existing.get("metadatas") or []
    if not ids:
        return
    updated_metadatas = [{**(meta or {}), "is_latest": False} for meta in metadatas]
    vectorstore._collection.update(ids=ids, metadatas=updated_metadatas)


def _extract_row_field(row_dict: dict, candidates: tuple[str, ...], fallback: str) -> str:
    """Extract employee_id or team_id from an Excel row by common column names."""
    lowered = {str(k).strip().lower(): v for k, v in row_dict.items()}
    for key in candidates:
        val = lowered.get(key)
        if val is not None and str(val).strip() and str(val).strip().lower() != "nan":
            return str(val).strip()
    return fallback


def _load_pdf(content: bytes, filename: str, base_meta: dict) -> list[Document]:
    """Extract and chunk text from a PDF file page by page."""
    reader = PdfReader(BytesIO(content))
    docs: list[Document] = []
    for page_num, page in enumerate(reader.pages, start=1):
        text = (page.extract_text() or "").strip()
        if not text:
            continue
        for chunk in _TEXT_SPLITTER.split_text(text):
            docs.append(
                Document(
                    page_content=chunk,
                    metadata={**base_meta, "source": filename, "locator": f"page {page_num}"},
                )
            )
    return docs


def _load_docx(content: bytes, filename: str, base_meta: dict) -> list[Document]:
    """Extract and chunk text from a DOCX file."""
    document = docx.Document(BytesIO(content))
    paragraphs = [p.text.strip() for p in document.paragraphs if p.text.strip()]
    full_text = "\n".join(paragraphs)
    if not full_text:
        return []
    docs: list[Document] = []
    for idx, chunk in enumerate(_TEXT_SPLITTER.split_text(full_text), start=1):
        docs.append(
            Document(
                page_content=chunk,
                metadata={**base_meta, "source": filename, "locator": f"section {idx}"},
            )
        )
    return docs


def _load_excel(
    content: bytes,
    filename: str,
    base_meta: dict,
    default_employee_id: str,
    default_team_id: str,
) -> list[Document]:
    """Convert each Excel row into a structured text document with row metadata."""
    excel_file = pd.ExcelFile(BytesIO(content))
    docs: list[Document] = []
    for sheet_name in excel_file.sheet_names:
        df = excel_file.parse(sheet_name)
        if df.empty:
            continue
        for row_idx, row in df.iterrows():
            row_dict = row.to_dict()
            parts = [
                f"{col}: {val}"
                for col, val in row_dict.items()
                if val is not None and str(val).strip() and str(val).strip().lower() != "nan"
            ]
            if not parts:
                continue
            emp_id = _extract_row_field(
                row_dict, ("employee_id", "emp_id", "employee id", "emp id"), default_employee_id
            )
            team_id = _extract_row_field(
                row_dict, ("team_id", "team", "department", "dept"), default_team_id
            )
            row_text = f"Sheet: {sheet_name} | " + " | ".join(parts)
            docs.append(
                Document(
                    page_content=row_text,
                    metadata={
                        **base_meta,
                        "source": filename,
                        "locator": f"{sheet_name} row {row_idx + 2}",
                        "employee_id": emp_id,
                        "team_id": team_id,
                    },
                )
            )
    return docs


def ingest_file(
    filename: str,
    content: bytes,
    doc_type: DocType,
    allowed_roles: list[str],
    doc_key: str = "",
    version: int = 1,
    default_employee_id: str = "",
    default_team_id: str = "",
) -> dict:
    """Parse, chunk, tag, and index an uploaded HR document version into ChromaDB."""
    ext = Path(filename).suffix.lower()
    if ext not in {".pdf", ".docx", ".xlsx", ".xls"}:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported file format '{ext}'. Supported: .pdf, .docx, .xlsx, .xls",
        )

    resolved_key = doc_key.strip() or filename.strip()
    role_flags = _normalize_roles(allowed_roles)
    base_meta = {
        "doc_key": resolved_key,
        "version": version,
        "is_latest": True,
        "doc_type": doc_type,
        "employee_id": default_employee_id.strip(),
        "team_id": default_team_id.strip(),
        **role_flags,
    }

    if ext == ".pdf":
        docs = _load_pdf(content, filename, base_meta)
    elif ext == ".docx":
        docs = _load_docx(content, filename, base_meta)
    else:
        docs = _load_excel(content, filename, base_meta, default_employee_id, default_team_id)

    if not docs:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No readable text or rows found in the uploaded file.",
        )

    vectorstore = get_vectorstore()
    _archive_previous_chunks(vectorstore, resolved_key)

    ids = [
        _make_chunk_id(resolved_key, version, doc.metadata["locator"], idx)
        for idx, doc in enumerate(docs)
    ]
    vectorstore.add_documents(documents=docs, ids=ids)

    return {
        "filename": filename,
        "doc_key": resolved_key,
        "version": version,
        "doc_type": doc_type,
        "chunks_indexed": len(docs),
    }
