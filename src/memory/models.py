""" Defines the typing models for different forms of experiences"""

from __future__ import annotations
from typing import Literal, Optional, Any, get_args
from pydantic import BaseModel, Field
import re

ExpTypes = Literal["course", "extracurricular", "team", "project", "education", "personal education", "work"]

def get_exp_types() -> list[str]:
    return get_args(ExpTypes)

class Meta(BaseModel):
    """ Base metadata parsed from experience markdown frontmatter """

    type: ExpTypes
    title: str
    start_date: str
    end_date: Optional[str] = None

    @staticmethod
    def _parse_frontmatter(text: str) -> dict[str, str]:
        return {
            key.strip(): value.strip()
            for line in text.splitlines()
            if line.strip()
            for key, value in [line.split(":", 1)]
        }

    def __new__(cls, text: str | None = None, **kwargs):
        # custom allocator to decide if we need to allocate for company meta or meta
        if cls is Meta and text is not None:
            parsed = cls._parse_frontmatter(text)
            if parsed.get("type") == "work":
                return super().__new__(CompanyMeta)
            if parsed.get("type") == "education":
                return super().__new__(EducationMeta)
            if parsed.get("type") == "project":
                return super().__new__(ProjectMeta)
            if parsed.get("type") == "extracurricular":
                return super().__new__(ExtracurricularMeta)
        return super().__new__(cls)

    def __init__(self, text: str | None = None, **kwargs):
        if text is not None:
            kwargs = {**self._parse_frontmatter(text), **kwargs}
        super().__init__(**kwargs)


class CompanyMeta(Meta):
    """ Metadata for work experiences """

    type: str = "work"
    company: str
    location: str


class EducationMeta(Meta):
    """ Metadata for education experiences """

    type: str = "education"
    degree: str


class ProjectMeta(Meta):
    """ Metadata for project experiences """

    type: str = "project"
    link: Optional[str] = None


class ExtracurricularMeta(Meta):
    """ Metadata for project experiences """

    type: str = "extracurricular"
    company: str
    location: str


class ExpDoc(BaseModel):
    """ Parsed experience document with metadata, content, and hierarchy """

    id: str
    metadata: Meta
    content: str

    def __init__(self, id: str, text: str, **kwargs):

        extracted = re.search(r"---(.+?)---(.+)", text.strip(), re.DOTALL)
        if not extracted:
            raise Exception("Failed to parse ExpDoc. Incorrect format encountered.")

        raw_metadata, content = extracted.group(1), extracted.group(2).strip()

        super().__init__(id=id, metadata=Meta(raw_metadata), content=content, **kwargs)

        