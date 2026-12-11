""" Defines the typing models for different forms of experiences"""

from __future__ import annotations
from typing import Literal, Optional, Any
from pydantic import BaseModel, Field
import re

class Meta(BaseModel):
    """ Base metadata parsed from experience markdown frontmatter """

    type: Literal["course", "extracurricular", "team", "project", "education", "work"]
    title: str
    start_date: str
    end_date: str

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


class ExpContainer(BaseModel):
    """ Directory node representing a category or parent experience folder """

    name: str
    parent: Optional[Any] = None


class ExpDoc(BaseModel):
    """ Parsed experience document with metadata, content, and hierarchy """

    metadata: Meta
    content: str
    associated: list[ExpDoc] = Field(default_factory=list)
    parent: Optional[Any] = None

    def __init__(self, text: str, **kwargs):

        extracted = re.search(r"---(.+?)---(.+)", text.strip(), re.DOTALL)
        if not extracted:
            raise Exception("Failed to parse ExpDoc. Incorrect format encountered.")

        raw_metadata, content = extracted.group(1), extracted.group(2).strip()

        super().__init__(metadata=Meta(raw_metadata), content=content, **kwargs)

        