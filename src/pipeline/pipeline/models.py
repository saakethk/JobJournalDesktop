""" Models for sections of a resume """

from __future__ import annotations
from dataclasses import dataclass
from datetime import datetime

from ...memory import get_exp_types, ExpTypes
from ..writer import Bullet

# RESUME TYPES

@dataclass
class Resume:
    header: Header
    sections: list[Section]

@dataclass
class Header:
    name: str
    links: dict

@dataclass
class Section:
    title: str
    items: list[ExpItem | EducationItem | SkillItem]

@dataclass
class SkillItem:
    title: str
    items: list[str]

@dataclass
class ExpItem:
    # same for work and extracurricular
    id: str
    title: str
    company: str
    location: str
    start_date: datetime
    end_date: datetime
    bullets: list[str]

@dataclass
class EducationItem:
    id: str
    title: str
    degree: str
    start_date: datetime
    end_date: datetime
    relevant_courses: list[str]

@dataclass
class ProjectItem:
    id: str
    title: str
    start_date: datetime
    end_date: datetime
    summary: str
    link: str

# COVER LETTER TYPES

@dataclass
class CoverLetter:
    header: Header
    paras: list[str]
