"""Immutable Pydantic resume edit operations; each apply(doc) returns a new validated Resume."""

from __future__ import annotations

from typing import Any, Optional

from pydantic import BaseModel, Field

from ...models import EducationItem, ExpItem, ProjectItem, Resume, Section, SkillItem


def _find_section_idx(doc: Resume, section_title: str) -> Optional[int]:
    target = section_title.strip().lower()
    for idx, sec in enumerate(doc.sections):
        if sec.title.strip().lower() == target:
            return idx
    for idx, sec in enumerate(doc.sections):
        if target and target in sec.title.strip().lower():
            return idx
    return None


def _find_item_idx(sec: Section, item_id: str) -> Optional[int]:
    target = item_id.strip().lower()
    for idx, item in enumerate(sec.items):
        if str(getattr(item, "id", "")).strip().lower() == target:
            return idx
    return None


def _copy_doc(doc: Resume) -> Resume:
    return Resume.model_validate(doc.to_dict())


class UpdateExperienceBullet(BaseModel):
    """Replace a bullet (0-based index) on an ExpItem inside the given resume section."""

    section_title: str
    item_id: str
    bullet_index: int
    new_text: str

    def apply(self, doc: Resume, repo: Any = None) -> Resume:
        out = _copy_doc(doc)
        s_idx = _find_section_idx(out, self.section_title)
        if s_idx is None:
            raise ValueError(f"Section '{self.section_title}' not found.")
        i_idx = _find_item_idx(out.sections[s_idx], self.item_id)
        if i_idx is None or not isinstance(out.sections[s_idx].items[i_idx], ExpItem):
            raise ValueError(f"ExpItem '{self.item_id}' not found in '{out.sections[s_idx].title}'.")
        item: ExpItem = out.sections[s_idx].items[i_idx]  # type: ignore[assignment]
        if not (0 <= self.bullet_index < len(item.bullets)):
            raise ValueError(f"bullet_index {self.bullet_index} out of range.")
        item.bullets[self.bullet_index] = self.new_text.strip()
        return Resume.model_validate(out.to_dict())


class AddExperienceBullet(BaseModel):
    """Add a bullet point to an ExpItem (index=-1 appends to the end)."""

    section_title: str
    item_id: str
    text: str
    index: int = -1

    def apply(self, doc: Resume, repo: Any = None) -> Resume:
        clean = self.text.strip()
        if not clean:
            raise ValueError("Bullet text cannot be empty.")
        out = _copy_doc(doc)
        s_idx = _find_section_idx(out, self.section_title)
        if s_idx is None:
            raise ValueError(f"Section '{self.section_title}' not found.")
        i_idx = _find_item_idx(out.sections[s_idx], self.item_id)
        if i_idx is None or not isinstance(out.sections[s_idx].items[i_idx], ExpItem):
            raise ValueError(f"ExpItem '{self.item_id}' not found in '{out.sections[s_idx].title}'.")
        item: ExpItem = out.sections[s_idx].items[i_idx]  # type: ignore[assignment]
        if 0 <= self.index <= len(item.bullets):
            item.bullets.insert(self.index, clean)
        else:
            item.bullets.append(clean)
        return Resume.model_validate(out.to_dict())


class RemoveExperienceBullet(BaseModel):
    """Remove a bullet (0-based index) from an ExpItem."""

    section_title: str
    item_id: str
    bullet_index: int

    def apply(self, doc: Resume, repo: Any = None) -> Resume:
        out = _copy_doc(doc)
        s_idx = _find_section_idx(out, self.section_title)
        if s_idx is None:
            raise ValueError(f"Section '{self.section_title}' not found.")
        i_idx = _find_item_idx(out.sections[s_idx], self.item_id)
        if i_idx is None or not isinstance(out.sections[s_idx].items[i_idx], ExpItem):
            raise ValueError(f"ExpItem '{self.item_id}' not found in '{out.sections[s_idx].title}'.")
        item: ExpItem = out.sections[s_idx].items[i_idx]  # type: ignore[assignment]
        if not (0 <= self.bullet_index < len(item.bullets)):
            raise ValueError(f"bullet_index {self.bullet_index} out of range.")
        item.bullets.pop(self.bullet_index)
        return Resume.model_validate(out.to_dict())


class UpdateProjectSummary(BaseModel):
    """Update the summary text of a ProjectItem in the resume."""

    item_id: str
    summary: str

    def apply(self, doc: Resume, repo: Any = None) -> Resume:
        out = _copy_doc(doc)
        for sec in out.sections:
            i_idx = _find_item_idx(sec, self.item_id)
            if i_idx is not None and isinstance(sec.items[i_idx], ProjectItem):
                sec.items[i_idx].summary = self.summary.strip()  # type: ignore[union-attr]
                return Resume.model_validate(out.to_dict())
        raise ValueError(f"ProjectItem '{self.item_id}' not found on resume.")


class AddExperienceItem(BaseModel):
    """Add an experience from the user's library into a resume section using real metadata."""

    section_title: str
    exp_id: str
    bullets: Optional[list[str]] = Field(default=None)
    summary: str = ""

    def apply(self, doc: Resume, repo: Any = None) -> Resume:
        if repo is None:
            raise ValueError("Repository is required to add an experience item.")
        exp = repo.docs.get(self.exp_id)
        if exp is None:
            raise ValueError(f"Experience '{self.exp_id}' does not exist in the library.")
        out = _copy_doc(doc)
        s_idx = _find_section_idx(out, self.section_title)
        if s_idx is None:
            out.sections.append(Section(title=self.section_title.strip(), items=[]))
            s_idx = len(out.sections) - 1
        sec = out.sections[s_idx]
        if _find_item_idx(sec, self.exp_id) is not None:
            return out

        meta = exp.metadata
        if meta.type == "education":
            item: Any = EducationItem(
                id=exp.id,
                title=meta.title,
                degree=meta.degree or "",
                start_date=meta.start_date,
                end_date=meta.end_date or "Present",
                relevant_courses=[ch.metadata.title for ch in repo.get_children(exp.id)],
            )
        elif meta.type == "project":
            item = ProjectItem(
                id=exp.id,
                title=meta.title,
                start_date=meta.start_date,
                end_date=meta.end_date or "Present",
                summary=self.summary.strip(),
                link=meta.link or "",
            )
        else:
            item = ExpItem(
                id=exp.id,
                title=meta.title,
                company=meta.company or "",
                location=meta.location or "",
                start_date=meta.start_date,
                end_date=meta.end_date or "Present",
                bullets=[b.strip() for b in (self.bullets or []) if b.strip()],
            )
        sec.items.append(item)
        return Resume.model_validate(out.to_dict())


class RemoveItem(BaseModel):
    """Remove an item by id from the specified resume section."""

    section_title: str
    item_id: str

    def apply(self, doc: Resume, repo: Any = None) -> Resume:
        out = _copy_doc(doc)
        s_idx = _find_section_idx(out, self.section_title)
        if s_idx is None:
            raise ValueError(f"Section '{self.section_title}' not found.")
        sec = out.sections[s_idx]
        new_items = [i for i in sec.items if str(getattr(i, "id", "")).strip().lower() != self.item_id.strip().lower()]
        if len(new_items) == len(sec.items):
            raise ValueError(f"Item '{self.item_id}' not found in '{sec.title}'.")
        sec.items = new_items
        return Resume.model_validate(out.to_dict())


class RemoveSection(BaseModel):
    """Remove an entire section from the resume by title."""

    section_title: str

    def apply(self, doc: Resume, repo: Any = None) -> Resume:
        out = _copy_doc(doc)
        s_idx = _find_section_idx(out, self.section_title)
        if s_idx is None:
            raise ValueError(f"Section '{self.section_title}' not found.")
        out.sections.pop(s_idx)
        return Resume.model_validate(out.to_dict())


class ReorderSections(BaseModel):
    """Reorder resume sections according to the given list of titles."""

    section_titles: list[str]

    def apply(self, doc: Resume, repo: Any = None) -> Resume:
        out = _copy_doc(doc)
        existing = list(out.sections)
        ordered: list[Section] = []
        used: set[int] = set()
        for title in self.section_titles:
            target = title.strip().lower()
            for idx, sec in enumerate(existing):
                if idx not in used and sec.title.strip().lower() == target:
                    ordered.append(sec)
                    used.add(idx)
                    break
        for idx, sec in enumerate(existing):
            if idx not in used:
                ordered.append(sec)
        out.sections = ordered
        return Resume.model_validate(out.to_dict())


class UpdateSkills(BaseModel):
    """Set (or remove if empty) a skill category inside the resume's Skills section."""

    category: str
    items: list[str]

    def apply(self, doc: Resume, repo: Any = None) -> Resume:
        out = _copy_doc(doc)
        clean_items = [str(s).strip() for s in self.items if str(s).strip()]
        s_idx = _find_section_idx(out, "Skills")
        if s_idx is None:
            if not clean_items:
                return out
            out.sections.append(Section(title="Skills", items=[]))
            s_idx = len(out.sections) - 1

        sec = out.sections[s_idx]
        cat_low = self.category.strip().lower()
        for idx, entry in enumerate(sec.items):
            if isinstance(entry, SkillItem) and entry.title.strip().lower() == cat_low:
                if not clean_items:
                    sec.items.pop(idx)
                else:
                    entry.items = clean_items
                return Resume.model_validate(out.to_dict())

        if clean_items:
            sec.items.append(SkillItem(title=self.category.strip(), items=clean_items))
        return Resume.model_validate(out.to_dict())


class UpdateEducationCourses(BaseModel):
    """Replace the relevant_courses list on an EducationItem."""

    item_id: str
    courses: list[str]

    def apply(self, doc: Resume, repo: Any = None) -> Resume:
        out = _copy_doc(doc)
        for sec in out.sections:
            i_idx = _find_item_idx(sec, self.item_id)
            if i_idx is not None and isinstance(sec.items[i_idx], EducationItem):
                sec.items[i_idx].relevant_courses = [c.strip() for c in self.courses if c.strip()]  # type: ignore[union-attr]
                return Resume.model_validate(out.to_dict())
        raise ValueError(f"EducationItem '{self.item_id}' not found.")


RESUME_OPS: list[type[BaseModel]] = [
    UpdateExperienceBullet,
    AddExperienceBullet,
    RemoveExperienceBullet,
    UpdateProjectSummary,
    AddExperienceItem,
    RemoveItem,
    RemoveSection,
    ReorderSections,
    UpdateSkills,
    UpdateEducationCourses,
]
