"""Shared helper functions and read-only tools for the document editing agent."""

from __future__ import annotations

import json
import re
from typing import Any, Optional

from langchain_core.tools import BaseTool, tool

from ...llm.ranker import tokenize
from ...storage.memory import MemoryStore
from ...types import ApplicationRecord


def find_section(doc: dict[str, Any], section_title: str) -> Optional[dict[str, Any]]:
    target = section_title.strip().lower()
    for sec in doc.get("sections", []):
        if sec.get("title", "").strip().lower() == target:
            return sec
    for sec in doc.get("sections", []):
        if target and target in sec.get("title", "").strip().lower():
            return sec
    return None


def find_item(section: dict[str, Any], item_id: str) -> Optional[dict[str, Any]]:
    target = item_id.strip().lower()
    for item in section.get("items", []):
        if str(item.get("id", "")).strip().lower() == target:
            return item
    return None


def build_library_tools(
    mem: MemoryStore,
    app: ApplicationRecord,
    working_doc: dict[str, Any],
) -> list[BaseTool]:
    """Read-only tools for querying experiences, profile/skills, job context, and active doc."""

    @tool
    def search_experiences(query: str, exp_type: str = "") -> str:
        """Search the user's experience library by keywords and optional type (work, project, course, education, extracurricular, team, personal education)."""
        q_tokens = tokenize(query)
        q_low = (query or "").strip().lower()
        type_filter = (exp_type or "").strip().lower()
        scored: list[tuple[float, dict[str, Any]]] = []
        for doc in mem.docs.values():
            if type_filter and doc.metadata.type.lower() != type_filter:
                continue
            hay = f"{doc.metadata.title} {doc.metadata.company or ''} {doc.metadata.type} {doc.content}"
            doc_tokens = tokenize(hay)
            score = float(len(q_tokens & doc_tokens))
            if q_low and q_low in hay.lower():
                score += 3.0
            if q_low and score == 0:
                continue
            parent = mem.get_parent(doc.id)
            snippet = re.sub(r"\s+", " ", doc.content).strip()[:220]
            scored.append((
                score,
                {
                    "id": doc.id,
                    "type": doc.metadata.type,
                    "title": doc.metadata.title,
                    "company": doc.metadata.company,
                    "dates": f"{doc.metadata.start_date} – {doc.metadata.end_date or 'Present'}",
                    "parent_id": parent.id if parent else None,
                    "snippet": snippet,
                },
            ))
        scored.sort(key=lambda item: item[0], reverse=True)
        results = [entry for _, entry in scored[:8]]
        if not results:
            return f"No experiences matched '{query}'."
        return json.dumps(results, ensure_ascii=False)

    @tool
    def list_experiences(exp_type: str = "") -> str:
        """List all experiences (optionally filtered by type: work, project, course, education, extracurricular, team, personal education)."""
        type_filter = (exp_type or "").strip().lower()
        entries = []
        for doc in sorted(mem.docs.values(), key=lambda d: (d.metadata.type, d.metadata.title.lower())):
            if type_filter and doc.metadata.type.lower() != type_filter:
                continue
            parent = mem.get_parent(doc.id)
            entries.append({
                "id": doc.id,
                "type": doc.metadata.type,
                "title": doc.metadata.title,
                "company": doc.metadata.company,
                "dates": f"{doc.metadata.start_date} – {doc.metadata.end_date or 'Present'}",
                "parent_id": parent.id if parent else None,
            })
        return json.dumps(entries, ensure_ascii=False)

    @tool
    def get_experience(exp_id: str) -> str:
        """Fetch the full metadata, Markdown content, parent, and children of a specific experience by id."""
        doc = mem.docs.get(exp_id)
        if doc is None:
            return f"Error: experience '{exp_id}' not found."
        parent = mem.get_parent(exp_id)
        children = mem.get_children(exp_id)
        return json.dumps(
            {
                "id": doc.id,
                "type": doc.metadata.type,
                "title": doc.metadata.title,
                "company": doc.metadata.company,
                "location": doc.metadata.location,
                "degree": doc.metadata.degree,
                "link": doc.metadata.link,
                "start_date": doc.metadata.start_date,
                "end_date": doc.metadata.end_date or "Present",
                "parent_id": parent.id if parent else None,
                "children": [
                    {"id": ch.id, "type": ch.metadata.type, "title": ch.metadata.title}
                    for ch in children
                ],
                "content": doc.content,
            },
            ensure_ascii=False,
        )

    @tool
    def get_profile_and_skills() -> str:
        """Return the user's saved profile (name), links, and skills categories."""
        links = {k: v for k, v in mem.reserved_file_info.get("links.json", {}).items() if k != "type"}
        skills = {k: v for k, v in mem.reserved_file_info.get("skills.json", {}).items() if k != "type"}
        profile = {k: v for k, v in mem.reserved_file_info.get("profile.json", {}).items() if k != "type"}
        return json.dumps({"profile": profile, "links": links, "skills": skills}, ensure_ascii=False)

    @tool
    def get_job_context() -> str:
        """Return the target company, role, parsed requirements, and job description for this application."""
        return json.dumps(
            {
                "company": app.company,
                "role": app.role,
                "parsed_job_desc": app.parsed_job_desc,
                "job_description": (app.job_description or "")[:6000],
            },
            ensure_ascii=False,
        )

    @tool
    def get_current_document() -> str:
        """Return the current working document JSON reflecting any edits applied so far."""
        return json.dumps(working_doc, ensure_ascii=False)

    return [
        search_experiences,
        list_experiences,
        get_experience,
        get_profile_and_skills,
        get_job_context,
        get_current_document,
    ]
