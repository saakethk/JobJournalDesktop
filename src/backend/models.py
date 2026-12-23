"""Unified Pydantic v2 domain and persistence models for Job Journal.

URLs are stored as validated plain ``str`` values (never ``HttpUrl``) so all
serialized payloads are directly JSON- and Flet-msgpack-safe.
Saved models use ``extra="allow"`` so unknown fields survive load/save cycles.
"""

from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Annotated, Any, Callable, Literal, Optional, Union

from pydantic import BaseModel, ConfigDict, Field, model_validator

DocumentMode = Literal["resume", "cover_letter"]
ProgressCallback = Optional[Callable[[str], None]]

StageType = Literal["Saved", "Applied", "Interviewing", "Offer", "Rejected"]
STAGES: list[StageType] = ["Saved", "Applied", "Interviewing", "Offer"]

ExpType = Literal[
    "course",
    "extracurricular",
    "team",
    "project",
    "education",
    "personal education",
    "work",
]

EXP_TYPES: tuple[str, ...] = (
    "course",
    "extracurricular",
    "team",
    "project",
    "education",
    "personal education",
    "work",
)

CATEGORY_FOLDER_MAP: dict[str, str] = {
    "work": "work",
    "education": "education",
    "personal education": "education",
    "extracurricular": "extracurriculars",
    "project": "personal",
    "course": "education",
    "team": "extracurriculars",
}


def get_exp_types() -> list[str]:
    """Returns all supported experience types in canonical order."""
    return list(EXP_TYPES)


def make_id(prefix: str = "app") -> str:
    return f"{prefix}_{uuid.uuid4().hex[:8]}"


def _coerce_date_str(val: Any, *, default: str = "") -> str:
    if val is None or val == "":
        return default
    if isinstance(val, datetime):
        return val.date().isoformat()
    if isinstance(val, date):
        return val.isoformat()
    text = str(val).strip()
    if not text:
        return default
    if text.lower() == "present":
        return "Present"
    return text


class SavedModel(BaseModel):
    """Base for persisted models that preserve unknown fields across saves."""

    model_config = ConfigDict(extra="allow", populate_by_name=True)


class ExpMeta(SavedModel):
    """Metadata for an experience document."""

    type: str = "project"
    title: str = ""
    start_date: str = ""
    end_date: Optional[str] = "Present"
    company: Optional[str] = None
    location: Optional[str] = None
    degree: Optional[str] = None
    link: Optional[str] = None

    @model_validator(mode="before")
    @classmethod
    def _normalize_dates(cls, data: Any) -> Any:
        if not isinstance(data, dict):
            return data
        out = dict(data)
        out["start_date"] = _coerce_date_str(out.get("start_date"), default="")
        out["end_date"] = _coerce_date_str(out.get("end_date"), default="Present")
        if out.get("link") is not None:
            out["link"] = str(out["link"]).strip() or None
        return out


class ExpDoc(SavedModel):
    """Experience document holding id, metadata, and Markdown body."""

    id: str
    metadata: ExpMeta
    content: str = ""


class DeviceCodeRes(BaseModel):
    """GitHub OAuth device-flow code payload (plain strings for Flet safety)."""

    user_code: str
    verification_uri: str


class UpdateRepoResult(BaseModel):
    """Result returned by push_to_github."""

    up_to_date: bool = True
    owner: str = ""
    repo: str = ""
    branch: str = "main"
    updated_files: list[str] = Field(default_factory=list)
    deleted_files: list[str] = Field(default_factory=list)


class Header(SavedModel):
    name: str = ""
    links: dict[str, str] = Field(default_factory=dict)

    @model_validator(mode="before")
    @classmethod
    def _stringify_links(cls, data: Any) -> Any:
        if not isinstance(data, dict):
            return data
        out = dict(data)
        links = out.get("links")
        if isinstance(links, dict):
            out["links"] = {str(k): str(v) for k, v in links.items()}
        return out


class SkillItem(SavedModel):
    kind: Literal["SkillItem"] = Field(default="SkillItem", alias="_kind")
    title: str
    items: list[str] = Field(default_factory=list)


class EducationItem(SavedModel):
    kind: Literal["EducationItem"] = Field(default="EducationItem", alias="_kind")
    id: str
    title: str
    degree: str = ""
    start_date: Any = ""
    end_date: Any = "Present"
    relevant_courses: list[str] = Field(default_factory=list)


class ExpItem(SavedModel):
    kind: Literal["ExpItem"] = Field(default="ExpItem", alias="_kind")
    id: str
    title: str
    company: str = ""
    location: str = ""
    start_date: Any = ""
    end_date: Any = "Present"
    bullets: list[str] = Field(default_factory=list)


class ProjectItem(SavedModel):
    kind: Literal["ProjectItem"] = Field(default="ProjectItem", alias="_kind")
    id: str
    title: str
    start_date: Any = ""
    end_date: Any = "Present"
    summary: str = ""
    link: str = ""


ResumeItem = Annotated[
    Union[SkillItem, EducationItem, ExpItem, ProjectItem],
    Field(discriminator="kind"),
]


class Section(SavedModel):
    title: str
    items: list[ResumeItem] = Field(default_factory=list)


class Resume(SavedModel):
    header: Header
    sections: list[Section] = Field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return self.model_dump(mode="json", by_alias=True)


class CoverLetter(SavedModel):
    header: Header
    paras: list[str] = Field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return self.model_dump(mode="json", by_alias=True)


class ApplicationRecord(SavedModel):
    """Single job application tracked on the Kanban board and Document Builder."""

    id: str
    company: str
    role: str
    stage: StageType = "Saved"
    date_applied: str = ""
    deadline: str = ""
    job_description: str = ""
    notes: str = ""
    created_at: str = Field(default_factory=lambda: date.today().isoformat())
    parsed_job_desc: Optional[dict[str, Any]] = None
    resume: Optional[dict[str, Any]] = None
    cover_letter: Optional[dict[str, Any]] = None
    chat_history: list[dict[str, str]] = Field(default_factory=list)

    def days_ago_label(self) -> str:
        ref = self.date_applied or self.created_at
        if not ref:
            return "Recently added"
        try:
            dt = datetime.strptime(ref[:10], "%Y-%m-%d").date()
            delta = (date.today() - dt).days
            prefix = "Applied" if self.stage not in ("Saved", "Rejected") else self.stage
            if delta <= 0:
                return f"{prefix} today"
            if delta == 1:
                return f"{prefix} 1 day ago"
            return f"{prefix} {delta} days ago"
        except ValueError:
            return ref

    def deadline_label(self) -> Optional[str]:
        text = self.deadline.strip()
        if not text:
            return None
        try:
            formatted = datetime.strptime(text[:10], "%Y-%m-%d").strftime("%b %d, %Y")
            return f"Due {formatted}"
        except ValueError:
            return f"Due {text}"
