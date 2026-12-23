"""Read-only Pydantic operation classes for querying experiences and application context."""

from __future__ import annotations

import json
import re
from typing import Any, Optional

from pydantic import BaseModel, Field

from ...models import ApplicationRecord


def _norm_date(value: Optional[str], *, is_end: bool = False) -> str:
    text = (value or "").strip()
    if not text:
        return "9999-12-31" if is_end else "0000-01-01"
    if text.lower() == "present":
        return "9999-12-31"
    return text[:10]


class SearchExperiences(BaseModel):
    """Search experiences with a case-insensitive regex and optional metadata/date filters."""

    pattern: str = Field(default="", description="Regex matched against field (empty matches all).")
    field: str = Field(default="all", description="all | title | content | company | location | degree | link | id")
    exp_type: str = Field(default="", description="Filter by experience type.")
    start_date_after: str = Field(default="", description="ISO start date lower bound.")
    start_date_before: str = Field(default="", description="ISO start date upper bound.")
    end_date_after: str = Field(default="", description="ISO end date lower bound.")
    end_date_before: str = Field(default="", description="ISO end date upper bound.")
    parent_id: str = Field(default="", description="Restrict to direct children of this experience id.")

    def run(self, repo: Any) -> str:
        regex: Optional[re.Pattern[str]] = None
        if self.pattern:
            try:
                regex = re.compile(self.pattern, flags=re.IGNORECASE)
            except re.error as exc:
                return f"Error: invalid regex '{self.pattern}': {exc}"

        target_field = (self.field or "all").strip().lower()
        valid_fields = {"all", "title", "content", "company", "location", "degree", "link", "id"}
        if target_field not in valid_fields:
            return f"Error: invalid field '{self.field}'."

        type_filter = (self.exp_type or "").strip().lower()
        parent_filter = (self.parent_id or "").strip()
        s_after = self.start_date_after.strip()
        s_before = self.start_date_before.strip()
        e_after = self.end_date_after.strip()
        e_before = self.end_date_before.strip()

        results: list[dict[str, Any]] = []
        docs = sorted(
            repo.docs.values(),
            key=lambda d: (d.metadata.start_date or "", d.metadata.title.lower()),
            reverse=True,
        )
        for doc in docs:
            meta = doc.metadata
            if type_filter and meta.type.lower() != type_filter:
                continue
            parent = repo.get_parent(doc.id)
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

            if regex is not None:
                m = regex.search(hay)
                if not m:
                    continue
                snippet = re.sub(r"\s+", " ", hay[max(0, m.start() - 60):min(len(hay), m.end() + 120)]).strip()
            else:
                snippet = re.sub(r"\s+", " ", doc.content).strip()[:160]

            results.append({
                "id": doc.id,
                "type": meta.type,
                "title": meta.title,
                "company": meta.company,
                "dates": f"{meta.start_date} – {meta.end_date or 'Present'}",
                "parent_id": doc_parent_id,
                "snippet": snippet,
            })

        if not results:
            return "No experiences matched."
        return json.dumps(results[:15], ensure_ascii=False)


class ListExperiences(BaseModel):
    """List experiences (optionally filtered by type)."""

    exp_type: str = Field(default="", description="Optional experience type filter.")

    def run(self, repo: Any) -> str:
        type_filter = (self.exp_type or "").strip().lower()
        entries = []
        for doc in sorted(repo.docs.values(), key=lambda d: (d.metadata.type, d.metadata.title.lower())):
            if type_filter and doc.metadata.type.lower() != type_filter:
                continue
            parent = repo.get_parent(doc.id)
            entries.append({
                "id": doc.id,
                "type": doc.metadata.type,
                "title": doc.metadata.title,
                "company": doc.metadata.company,
                "dates": f"{doc.metadata.start_date} – {doc.metadata.end_date or 'Present'}",
                "parent_id": parent.id if parent else None,
            })
        return json.dumps(entries, ensure_ascii=False)


class GetExperience(BaseModel):
    """Fetch full metadata, content, parent, and children of a specific experience by id."""

    exp_id: str = Field(description="Experience ID to retrieve.")

    def run(self, repo: Any) -> str:
        doc = repo.docs.get(self.exp_id)
        if doc is None:
            return f"Error: experience '{self.exp_id}' not found."
        parent = repo.get_parent(self.exp_id)
        children = repo.get_children(self.exp_id)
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
                "children": [{"id": ch.id, "type": ch.metadata.type, "title": ch.metadata.title} for ch in children],
                "content": doc.content,
            },
            ensure_ascii=False,
        )


class GetProfileAndSkills(BaseModel):
    """Return the user's saved profile, links, and skills categories."""

    def run(self, repo: Any) -> str:
        links = {k: v for k, v in repo.reserved_file_info.get("links.json", {}).items() if k != "type"}
        skills = {k: v for k, v in repo.reserved_file_info.get("skills.json", {}).items() if k != "type"}
        profile = {k: v for k, v in repo.reserved_file_info.get("profile.json", {}).items() if k != "type"}
        return json.dumps({"profile": profile, "links": links, "skills": skills}, ensure_ascii=False)


class GetJobContext(BaseModel):
    """Return target company, role, parsed requirements, and job description."""

    def run(self, app: ApplicationRecord) -> str:
        return json.dumps(
            {
                "company": app.company,
                "role": app.role,
                "parsed_job_desc": app.parsed_job_desc,
                "job_description": (app.job_description or "")[:6000],
            },
            ensure_ascii=False,
        )


class GetCurrentDocument(BaseModel):
    """Return the current working document JSON reflecting edits applied so far."""

    def run(self, doc: Any) -> str:
        if hasattr(doc, "to_dict"):
            return json.dumps(doc.to_dict(), ensure_ascii=False)
        return json.dumps(doc, ensure_ascii=False)


READ_OPS: list[type[BaseModel]] = [
    SearchExperiences,
    ListExperiences,
    GetExperience,
    GetProfileAndSkills,
    GetJobContext,
    GetCurrentDocument,
]
