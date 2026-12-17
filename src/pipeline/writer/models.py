""" Schemas for bullet point generation """

from pydantic import BaseModel, Field
from typing import Annotated, Literal

class Bullet(BaseModel):
    bullet: str
    bullet_format: Annotated[
        Literal[
            "ACR",
            "XYZ",
            "PAR"
        ],
        Field(
            description=(
                """
                Format for bullet:
                - ACR: Action + Context/Method + Result (Starts with a punchy verb, names tools or approach, and ends with outcome)
                - XYZ: Accomplished [X] as measured by [Y] by doing [Z] (Great when you have clear metrics)
                - PAR: Problem - Action - Result (Useful when solving a specific issue)
                """
            )
        )
    ]

class Bullets(BaseModel):
    bullets: list[Bullet] = Field(description="A list of factually grounded bullets")

class Summary(BaseModel):
    summary: str = Field(description="A summary of a experience")

class CoverLetter(BaseModel):
    paras: list[str] = Field(description="A list of paragraphs for cover letter")