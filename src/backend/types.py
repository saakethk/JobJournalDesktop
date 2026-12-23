"""Domain types shared between the backend and application layers."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any, Callable, Literal, Optional
import uuid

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


@dataclass
class ExpMeta:
    """Metadata for an experience document."""

    type: str
    title: str
    start_date: str
    end_date: Optional[str] = "Present"
    company: Optional[str] = None
    location: Optional[str] = None
    degree: Optional[str] = None
    link: Optional[str] = None

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ExpMeta":
        return cls(
            type=str(data.get("type", "project")),
            title=str(data.get("title", "")),
            start_date=str(data.get("start_date", "")),
            end_date=str(data.get("end_date", "Present")) if data.get("end_date") is not None else "Present",
            company=data.get("company"),
            location=data.get("location"),
            degree=data.get("degree"),
            link=data.get("link"),
        )


@dataclass
class ExpDoc:
    """Experience document holding id, metadata, and Markdown body."""

    id: str
    metadata: ExpMeta
    content: str = ""


@dataclass
class DeviceCodeRes:
    """GitHub OAuth device-flow code payload."""

    user_code: str
    verification_uri: str


@dataclass
class UpdateRepoResult:
    """Result returned by push_to_github."""

    up_to_date: bool = True
    owner: str = ""
    repo: str = ""
    branch: str = "main"
    updated_files: list[str] = field(default_factory=list)
    deleted_files: list[str] = field(default_factory=list)


@dataclass
class Header:
    name: str
    links: dict[str, str] = field(default_factory=dict)


@dataclass
class SkillItem:
    title: str
    items: list[str] = field(default_factory=list)


@dataclass
class EducationItem:
    id: str
    title: str
    degree: str
    start_date: Any
    end_date: Any
    relevant_courses: list[str] = field(default_factory=list)


@dataclass
class ExpItem:
    id: str
    title: str
    company: str
    location: str
    start_date: Any
    end_date: Any
    bullets: list[str] = field(default_factory=list)


@dataclass
class ProjectItem:
    id: str
    title: str
    start_date: Any
    end_date: Any
    summary: str = ""
    link: str = ""


@dataclass
class Section:
    title: str
    items: list[Any] = field(default_factory=list)


@dataclass
class Resume:
    header: Header
    sections: list[Section] = field(default_factory=list)


@dataclass
class CoverLetter:
    header: Header
    paras: list[str] = field(default_factory=list)


@dataclass
class ApplicationRecord:
    """Single job application tracked on the Kanban board and Document Builder."""

    id: str
    company: str
    role: str
    stage: StageType = "Saved"
    date_applied: str = ""
    deadline: str = ""
    job_description: str = ""
    notes: str = ""
    created_at: str = field(default_factory=lambda: date.today().isoformat())
    parsed_job_desc: Optional[dict[str, Any]] = None
    resume: Optional[dict[str, Any]] = None
    cover_letter: Optional[dict[str, Any]] = None
    chat_history: list[dict[str, str]] = field(default_factory=list)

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
