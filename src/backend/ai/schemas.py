"""LLM output schemas kept separate from persisted domain models."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class ParsedJobDesc(BaseModel):
    """Structured fields extracted from a raw job posting."""

    job_title: str = ""
    company: str = ""
    requirements: list[str] = Field(default_factory=list)


class Bullet(BaseModel):
    """Single factually grounded resume bullet."""

    bullet: str
    bullet_format: Literal["ACR", "XYZ", "PAR"] = Field(
        default="ACR",
        description=(
            "ACR: Action + Context/Method + Result; "
            "XYZ: Accomplished [X] as measured by [Y] by doing [Z]; "
            "PAR: Problem - Action - Result"
        ),
    )


class BulletsOutput(BaseModel):
    """Structured list of generated resume bullets."""

    bullets: list[Bullet] = Field(default_factory=list)


class SummaryOutput(BaseModel):
    """Structured summary of a project or experience."""

    summary: str = ""


class CoverLetterOutput(BaseModel):
    """Structured list of cover letter paragraphs."""

    paras: list[str] = Field(default_factory=list)


class RankedEntry(BaseModel):
    """Relevance score for one candidate item."""

    index: int = Field(description="0-based index of the candidate item")
    score: float = Field(ge=0.0, le=1.0, description="Relevance score between 0.0 and 1.0")


class RankingOutput(BaseModel):
    """Relevance scores for all candidate items in a ranking call."""

    rankings: list[RankedEntry] = Field(default_factory=list)
