"""Shared helper functions and read-only tools for the document editing agent."""

from __future__ import annotations

import json
import re
from typing import Any, Optional

from langchain_core.tools import BaseTool, tool

from ...storage.memory import MemoryStore
from ...types import ApplicationRecord


def _norm_date(value: Optional[str], *, is_end: bool = False) -> str:
    text = (value or "").strip()
    if not text:
        return "9999-12-31" if is_end else "0000-01-01"
    if text.lower() == "present":
        return "9999-12-31"
    return text[:10]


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
    def search_experiences(
        pattern: str = "",
        field: str = "all",
        exp_type: str = "",
        start_date_after: str = "",
        start_date_before: str = "",
        end_date_after: str = "",
        end_date_before: str = "",
        parent_id: str = "",
    ) -> str:
        """Search experiences with a case-insensitive regex and optional metadata/date filters.

        - pattern: regex matched against `field` (empty matches all filtered entries).
        - field: all | title | content | company | location | degree | link | id.
        - exp_type: work | project | course | education | extracurricular | team | personal education.
        - start_date_after / start_date_before / end_date_after / end_date_before: ISO dates (e.g. '2025-01-01' or '2025-06'); 'Present' is treated as ongoing.
        - parent_id: restrict to direct children of this experience id.
        """
        regex: Optional[re.Pattern[str]] = None
        if pattern:
            try:
                regex = re.compile(pattern, flags=re.IGNORECASE)
            except re.error as exc:
                return f"Error: invalid regex '{pattern}': {exc}"

        target_field = (field or "all").strip().lower()
        valid_fields = {"all", "title", "content", "company", "location", "degree", "link", "id"}
        if target_field not in valid_fields:
            return f"Error: invalid field '{field}'. Choose one of: {', '.join(sorted(valid_fields))}."

        type_filter = (exp_type or "").strip().lower()
        parent_filter = (parent_id or "").strip()
        s_after = start_date_after.strip()
        s_before = start_date_before.strip()
        e_after = end_date_after.strip()
        e_before = end_date_before.strip()

        results: list[dict[str, Any]] = []
        for doc in sorted(mem.docs.values(), key=lambda d: (d.metadata.start_date or "", d.metadata.title.lower()), reverse=True):
            meta = doc.metadata
            if type_filter and meta.type.lower() != type_filter:
                continue

            parent = mem.get_parent(doc.id)
            doc_parent_id = parent.id if parent else None
            if parent_filter and doc_parent_id != parent_filter:
                continue

            s_val = _norm_date(meta.start_date, is_end=False)
            e_val = _norm_date(meta.end_date, is_end=True)
            if s_after and s_val < _norm_date(s_after, is_end=False):
                continue
            if s_before and s_val > _norm_date(s_before, is_end=False):
                continue
            if e_after and e_val < _norm_date(e_after, is_end=True):
                continue
            if e_before and e_val > _norm_date(e_before, is_end=True):
                continue

            if target_field == "title":
                hay = meta.title or ""
            elif target_field == "content":
                hay = doc.content or ""
            elif target_field == "company":
                hay = meta.company or ""
            elif target_field == "location":
                hay = meta.location or ""
            elif target_field == "degree":
                hay = meta.degree or ""
            elif target_field == "link":
                hay = meta.link or ""
            elif target_field == "id":
                hay = doc.id
            else:
                hay = "\n".join(
                    str(part)
                    for part in (doc.id, meta.type, meta.title, meta.company, meta.location, meta.degree, meta.link, doc.content)
                    if part
                )

            match_snippet = ""
            if regex is not None:
                m = regex.search(hay)
                if not m:
                    continue
                start = max(0, m.start() - 80)
                end = min(len(hay), m.end() + 140)
                match_snippet = re.sub(r"\s+", " ", hay[start:end]).strip()
            else:
                match_snippet = re.sub(r"\s+", " ", doc.content).strip()[:220]

            results.append({
                "id": doc.id,
                "type": meta.type,
                "title": meta.title,
                "company": meta.company,
                "start_date": meta.start_date,
                "end_date": meta.end_date or "Present",
                "parent_id": doc_parent_id,
                "snippet": match_snippet,
            })

        if not results:
            return "No experiences matched the search criteria."
        return json.dumps(results[:20], ensure_ascii=False)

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
