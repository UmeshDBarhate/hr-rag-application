"""Role-filtered Hybrid RAG query pipeline (Chroma Semantic + BM25 + RRF) with Gemini."""

import re

from langchain_core.documents import Document
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_google_genai import ChatGoogleGenerativeAI
from rank_bm25 import BM25Okapi

from app.auth import User
from app.config import get_settings
from app.vectorstore import get_vectorstore, require_google_api_key

SYSTEM_PROMPT = (
    "You are an HR Assistant. Answer the user's question using ONLY the provided HR context. "
    "Do not guess or use outside knowledge. "
    "If the answer is not present in the provided context, say clearly: "
    "'This information is not available in the accessible HR documents.'"
)


def _tokenize(text: str) -> list[str]:
    """Lowercase alphanumeric tokenization for BM25 keyword matching."""
    return re.findall(r"\w+", text.lower())


def build_role_filter(user: User) -> dict:
    """Build a Chroma metadata filter matching latest versions and the user's role/identity."""
    if user.role == "hr":
        return {"is_latest": True}

    if user.role == "manager":
        return {
            "$and": [
                {"is_latest": True},
                {
                    "$or": [
                        {"$and": [{"doc_type": "policy"}, {"role_manager": True}]},
                        {"$and": [{"doc_type": "employee_data"}, {"team_id": user.team_id}]},
                    ]
                },
            ]
        }

    # Employee role: latest general employee policies + own employee_data only
    return {
        "$and": [
            {"is_latest": True},
            {
                "$or": [
                    {"$and": [{"doc_type": "policy"}, {"role_employee": True}]},
                    {"$and": [{"doc_type": "employee_data"}, {"employee_id": user.employee_id}]},
                ]
            },
        ]
    }


def _bm25_search(vectorstore, question: str, where_filter: dict | None, limit: int) -> list[Document]:
    """Run BM25 keyword search strictly over role-filtered Chroma documents."""
    query_tokens = _tokenize(question)
    if not query_tokens:
        return []

    get_kwargs: dict = {"include": ["documents", "metadatas"]}
    if where_filter is not None:
        get_kwargs["where"] = where_filter

    raw = vectorstore.get(**get_kwargs)
    raw_docs = raw.get("documents") or []
    raw_metas = raw.get("metadatas") or []
    if not raw_docs:
        return []

    tokenized_corpus = [_tokenize(text) for text in raw_docs]
    bm25 = BM25Okapi(tokenized_corpus)
    scores = bm25.get_scores(query_tokens)

    ranked_indices = sorted(
        (idx for idx, score in enumerate(scores) if score > 0),
        key=lambda idx: scores[idx],
        reverse=True,
    )[:limit]

    return [
        Document(
            page_content=raw_docs[idx],
            metadata=raw_metas[idx] if idx < len(raw_metas) and raw_metas[idx] else {},
        )
        for idx in ranked_indices
    ]


def _rrf_merge(
    semantic_docs: list[Document],
    bm25_docs: list[Document],
    top_k: int,
    rrf_k: int = 60,
) -> list[Document]:
    """Merge semantic and BM25 rankings using Reciprocal Rank Fusion."""
    scores: dict[tuple[str, str, str], float] = {}
    doc_map: dict[tuple[str, str, str], Document] = {}

    for doc_list in (semantic_docs, bm25_docs):
        for rank, doc in enumerate(doc_list, start=1):
            key = (
                str(doc.metadata.get("source", "")),
                str(doc.metadata.get("locator", "")),
                doc.page_content[:80],
            )
            doc_map[key] = doc
            scores[key] = scores.get(key, 0.0) + (1.0 / (rrf_k + rank))

    sorted_keys = sorted(scores.keys(), key=lambda k: scores[k], reverse=True)
    return [doc_map[k] for k in sorted_keys[:top_k]]


def _format_history(chat_history: list[dict]) -> str:
    """Format recent chat turns for prompt context."""
    lines = []
    for msg in chat_history:
        role_label = "User" if msg.get("role") == "user" else "Assistant"
        lines.append(f"{role_label}: {msg.get('content', '')}")
    return "\n".join(lines)


def _rewrite_followup_query(
    llm: ChatGoogleGenerativeAI,
    question: str,
    chat_history: list[dict],
) -> str:
    """Rewrite a follow-up question into a standalone search query using recent history."""
    if not chat_history:
        return question
    history_text = _format_history(chat_history)
    prompt = (
        "Given the conversation history and a follow-up question, rewrite the follow-up "
        "question into a concise standalone search query for HR documents. "
        "Return ONLY the rewritten query, nothing else.\n\n"
        f"Conversation:\n{history_text}\n\n"
        f"Follow-up question: {question}"
    )
    rewritten = llm.invoke([HumanMessage(content=prompt)])
    text = str(rewritten.content).strip()
    return text or question


def ask_hr_question(
    question: str,
    user: User,
    top_k: int = 5,
    chat_history: list[dict] | None = None,
) -> dict:
    """Retrieve role-allowed chunks via Hybrid Search (Semantic + BM25 + RRF) and answer with Gemini."""
    settings = get_settings()
    api_key = require_google_api_key()
    llm = ChatGoogleGenerativeAI(
        model=settings.gemini_model,
        google_api_key=api_key,
        temperature=0.1,
    )

    history = chat_history or []
    search_query = _rewrite_followup_query(llm, question, history)

    vectorstore = get_vectorstore()
    where_filter = build_role_filter(user)
    candidate_k = top_k * 2

    semantic_docs = vectorstore.similarity_search(
        query=search_query,
        k=candidate_k,
        filter=where_filter,
    )
    bm25_docs = _bm25_search(
        vectorstore=vectorstore,
        question=search_query,
        where_filter=where_filter,
        limit=candidate_k,
    )
    docs = _rrf_merge(semantic_docs, bm25_docs, top_k=top_k)

    if not docs:
        return {
            "answer": "This information is not available in the accessible HR documents.",
            "sources": [],
        }

    context_blocks = []
    sources = []
    seen_sources = set()

    for doc in docs:
        src = doc.metadata.get("source", "unknown")
        locator = doc.metadata.get("locator", "")
        doc_type = doc.metadata.get("doc_type", "")
        version = doc.metadata.get("version", 1)
        context_blocks.append(f"[{src} v{version} - {locator}]\n{doc.page_content}")

        key = (src, locator, doc_type, version)
        if key not in seen_sources:
            seen_sources.add(key)
            sources.append(
                {
                    "source": src,
                    "version": version,
                    "locator": locator,
                    "doc_type": doc_type,
                }
            )

    history_block = f"Conversation History:\n{_format_history(history)}\n\n" if history else ""
    prompt_text = (
        f"{history_block}"
        f"Context:\n{chr(10).join(context_blocks)}\n\n"
        f"User Role: {user.role} (Employee ID: {user.employee_id}, Team: {user.team_id})\n"
        f"Question: {question}"
    )

    response = llm.invoke(
        [
            SystemMessage(content=SYSTEM_PROMPT),
            HumanMessage(content=prompt_text),
        ]
    )

    return {
        "answer": response.content,
        "sources": sources,
    }
