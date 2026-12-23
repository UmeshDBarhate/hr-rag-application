"""Shared ChromaDB and Gemini embedding factory."""

from fastapi import HTTPException, status
from langchain_chroma import Chroma
from langchain_google_genai import GoogleGenerativeAIEmbeddings

from app.config import get_settings


def require_google_api_key() -> str:
    """Ensure GOOGLE_API_KEY is configured before calling Gemini."""
    settings = get_settings()
    if not settings.google_api_key or settings.google_api_key == "your_google_api_key_here":
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="GOOGLE_API_KEY is not configured in .env.",
        )
    return settings.google_api_key


def get_embeddings() -> GoogleGenerativeAIEmbeddings:
    """Create the Gemini embeddings client."""
    settings = get_settings()
    api_key = require_google_api_key()
    return GoogleGenerativeAIEmbeddings(
        model=settings.embedding_model,
        google_api_key=api_key,
    )


def get_vectorstore() -> Chroma:
    """Return the persistent Chroma vector store instance."""
    settings = get_settings()
    return Chroma(
        collection_name=settings.chroma_collection,
        embedding_function=get_embeddings(),
        persist_directory=settings.chroma_dir,
    )
