"""Tests for role-based Chroma filters and Hybrid RRF merging."""

from langchain_core.documents import Document

from app.auth import User
from app.rag import _rrf_merge, build_role_filter


def test_build_role_filter_enforces_is_latest_and_scope():
    hr = User(id=1, username="hr", full_name="HR", role="hr", employee_id="E1", team_id="HR")
    mgr = User(id=2, username="mgr", full_name="Mgr", role="manager", employee_id="E2", team_id="ENG")
    emp = User(id=3, username="emp", full_name="Emp", role="employee", employee_id="E3", team_id="ENG")

    assert build_role_filter(hr) == {"is_latest": True}

    mgr_filter = build_role_filter(mgr)
    assert mgr_filter["$and"][0] == {"is_latest": True}
    assert mgr_filter["$and"][1]["$or"][1]["$and"][1] == {"team_id": "ENG"}

    emp_filter = build_role_filter(emp)
    assert emp_filter["$and"][0] == {"is_latest": True}
    assert emp_filter["$and"][1]["$or"][1]["$and"][1] == {"employee_id": "E3"}


def test_rrf_merge_prioritizes_overlap_and_respects_top_k():
    d1 = Document(page_content="Sick leave is 10 days.", metadata={"source": "p.docx", "locator": "s1"})
    d2 = Document(page_content="EMP101 was absent on 2026-12-11.", metadata={"source": "a.xlsx", "locator": "r2"})
    d3 = Document(page_content="WFH policy allows 2 days.", metadata={"source": "p.docx", "locator": "s2"})

    semantic = [d1, d2]
    bm25 = [d2, d3]

    merged = _rrf_merge(semantic, bm25, top_k=2)
    assert len(merged) == 2
    assert merged[0].page_content == d2.page_content
