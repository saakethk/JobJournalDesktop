"""Targeted resume editing tools for the document agent."""

from __future__ import annotations

from typing import Any, Optional

from langchain_core.tools import BaseTool, tool

from ...storage.memory import MemoryStore
from .library import find_item, find_section


def build_resume_tools(mem: MemoryStore, working_doc: dict[str, Any]) -> list[BaseTool]:
    """Mutates working_doc in place using validated, targeted resume operations."""

    @tool
    def update_experience_bullet(section_title: str, item_id: str, bullet_index: int, new_text: str) -> str:
        """Replace a bullet (0-based index) on an ExpItem inside the given resume section."""
        sec = find_section(working_doc, section_title)
        if sec is None:
            return f"Error: section '{section_title}' not found."
        item = find_item(sec, item_id)
        if item is None:
            return f"Error: item '{item_id}' not found in '{sec['title']}'."
        bullets = item.get("bullets")
        if not isinstance(bullets, list) or not (0 <= bullet_index < len(bullets)):
            return f"Error: bullet_index {bullet_index} out of range."
        bullets[bullet_index] = new_text.strip()
        return f"Updated bullet {bullet_index} on '{item_id}'."

    @tool
    def add_experience_bullet(section_title: str, item_id: str, text: str, index: int = -1) -> str:
        """Add a bullet point to an ExpItem (index=-1 appends to the end)."""
        sec = find_section(working_doc, section_title)
        if sec is None:
            return f"Error: section '{section_title}' not found."
        item = find_item(sec, item_id)
        if item is None or item.get("_kind") != "ExpItem":
            return f"Error: ExpItem '{item_id}' not found in '{sec['title']}'."
        bullets = item.setdefault("bullets", [])
        clean = text.strip()
        if not clean:
            return "Error: bullet text cannot be empty."
        if 0 <= index <= len(bullets):
            bullets.insert(index, clean)
        else:
            bullets.append(clean)
        return f"Added bullet to '{item_id}'."

    @tool
    def remove_experience_bullet(section_title: str, item_id: str, bullet_index: int) -> str:
        """Remove a bullet (0-based index) from an ExpItem."""
        sec = find_section(working_doc, section_title)
        if sec is None:
            return f"Error: section '{section_title}' not found."
        item = find_item(sec, item_id)
        if item is None:
            return f"Error: item '{item_id}' not found in '{sec['title']}'."
        bullets = item.get("bullets")
        if not isinstance(bullets, list) or not (0 <= bullet_index < len(bullets)):
            return f"Error: bullet_index {bullet_index} out of range."
        bullets.pop(bullet_index)
        return f"Removed bullet {bullet_index} from '{item_id}'."

    @tool
    def update_project_summary(item_id: str, summary: str) -> str:
        """Update the summary text of a ProjectItem in the resume."""
        for sec in working_doc.get("sections", []):
            item = find_item(sec, item_id)
            if item is not None and item.get("_kind") == "ProjectItem":
                item["summary"] = summary.strip()
                return f"Updated summary for project '{item_id}'."
        return f"Error: ProjectItem '{item_id}' not found on resume."

    @tool
    def add_experience_item(
        section_title: str,
        exp_id: str,
        bullets: Optional[list[str]] = None,
        summary: str = "",
    ) -> str:
        """Add an experience from the user's library into a resume section using its real metadata."""
        exp = mem.docs.get(exp_id)
        if exp is None:
            return f"Error: experience '{exp_id}' does not exist in the library."
        sec = find_section(working_doc, section_title)
        if sec is None:
            sec = {"title": section_title.strip(), "items": []}
            working_doc.setdefault("sections", []).append(sec)
        if find_item(sec, exp_id) is not None:
            return f"Item '{exp_id}' is already in '{sec['title']}'."

        meta = exp.metadata
        if meta.type == "education":
            item: dict[str, Any] = {
                "_kind": "EducationItem",
                "id": exp.id,
                "title": meta.title,
                "degree": meta.degree or "",
                "start_date": meta.start_date,
                "end_date": meta.end_date or "Present",
                "relevant_courses": [ch.metadata.title for ch in mem.get_children(exp.id)],
            }
        elif meta.type == "project":
            item = {
                "_kind": "ProjectItem",
                "id": exp.id,
                "title": meta.title,
                "start_date": meta.start_date,
                "end_date": meta.end_date or "Present",
                "summary": summary.strip(),
                "link": meta.link or "",
            }
        else:
            item = {
                "_kind": "ExpItem",
                "id": exp.id,
                "title": meta.title,
                "company": meta.company or "",
                "location": meta.location or "",
                "start_date": meta.start_date,
                "end_date": meta.end_date or "Present",
                "bullets": [b.strip() for b in (bullets or []) if b.strip()],
            }
        sec["items"].append(item)
        return f"Added '{meta.title}' ({exp.id}) to section '{sec['title']}'."

    @tool
    def remove_item(section_title: str, item_id: str) -> str:
        """Remove an item by id from the specified resume section."""
        sec = find_section(working_doc, section_title)
        if sec is None:
            return f"Error: section '{section_title}' not found."
        items = sec.get("items", [])
        new_items = [i for i in items if str(i.get("id", "")).strip().lower() != item_id.strip().lower()]
        if len(new_items) == len(items):
            return f"Error: item '{item_id}' not found in '{sec['title']}'."
        sec["items"] = new_items
        return f"Removed '{item_id}' from '{sec['title']}'."

    @tool
    def remove_section(section_title: str) -> str:
        """Remove an entire section from the resume by title."""
        sec = find_section(working_doc, section_title)
        if sec is None:
            return f"Error: section '{section_title}' not found."
        working_doc["sections"] = [s for s in working_doc.get("sections", []) if s is not sec]
        return f"Removed section '{sec['title']}'."

    @tool
    def reorder_sections(section_titles: list[str]) -> str:
        """Reorder resume sections according to the given list of titles."""
        existing = list(working_doc.get("sections", []))
        ordered: list[dict[str, Any]] = []
        used: set[int] = set()
        for title in section_titles:
            target = title.strip().lower()
            for idx, sec in enumerate(existing):
                if idx not in used and sec.get("title", "").strip().lower() == target:
                    ordered.append(sec)
                    used.add(idx)
                    break
        for idx, sec in enumerate(existing):
            if idx not in used:
                ordered.append(sec)
        working_doc["sections"] = ordered
        return "Reordered sections: " + ", ".join(s.get("title", "") for s in ordered)

    @tool
    def update_skills(category: str, items: list[str]) -> str:
        """Set (or remove if empty) a skill category inside the resume's Skills section."""
        sec = find_section(working_doc, "Skills")
        clean_items = [str(s).strip() for s in items if str(s).strip()]
        if sec is None:
            if not clean_items:
                return "Skills section does not exist."
            sec = {"title": "Skills", "items": []}
            working_doc.setdefault("sections", []).append(sec)

        cat_low = category.strip().lower()
        for entry in sec["items"]:
            if entry.get("_kind") == "SkillItem" and entry.get("title", "").strip().lower() == cat_low:
                if not clean_items:
                    sec["items"].remove(entry)
                    return f"Removed skill category '{entry['title']}'."
                entry["items"] = clean_items
                return f"Updated skill category '{entry['title']}'."

        if not clean_items:
            return f"Skill category '{category}' not found."
        sec["items"].append({"_kind": "SkillItem", "title": category.strip(), "items": clean_items})
        return f"Added skill category '{category.strip()}'."

    @tool
    def update_education_courses(item_id: str, courses: list[str]) -> str:
        """Replace the relevant_courses list on an EducationItem."""
        for sec in working_doc.get("sections", []):
            item = find_item(sec, item_id)
            if item is not None and item.get("_kind") == "EducationItem":
                item["relevant_courses"] = [c.strip() for c in courses if c.strip()]
                return f"Updated coursework for '{item_id}'."
        return f"Error: EducationItem '{item_id}' not found."

    return [
        update_experience_bullet,
        add_experience_bullet,
        remove_experience_bullet,
        update_project_summary,
        add_experience_item,
        remove_item,
        remove_section,
        reorder_sections,
        update_skills,
        update_education_courses,
    ]
