""" Defines the typing models for different forms of experiences"""

from __future__ import annotations
from typing import Literal, Optional, Any
from pydantic import BaseModel, Field

class Meta(BaseModel):
    """ Base metadata parsed from experience markdown frontmatter """

    type: Literal["course", "extracurricular", "team", "project", "education", "work"]
    title: str
    start_date: str
    end_date: str


class CompanyMeta(Meta):
    """ Metadata for work experiences """

    type: str = "work"
    company: str
    location: str


class ExpContainer(BaseModel):
    """ Directory node representing a category or parent experience folder """

    name: str
    parent: Optional[Any] = None


class Exp(BaseModel):
    """ Parsed experience document with metadata, content, and hierarchy """

    metadata: Meta
    content: str
    associated: list[Exp] = Field(default_factory=list)
    parent: Optional[Any] = None