""" Models for sections of a resume """

from dataclasses import dataclass
from datetime import datetime

from ...memory import get_exp_types, ExpTypes
from ..bullets_gen import Bullet

@dataclass
class SectionItem:
    title: str
    bullets: list[Bullet]

@dataclass
class EducationItem:
    title: str
    degree_type: str
    start_date: datetime
    end_date: datetime
    relevant_courses: list[str]

@dataclass
class Section:
    title: str
    items: list[SectionItem | EducationItem]

@dataclass
class Header:
    name: str
    links: dict

@dataclass
class Resume:
    header: Header
    sections: list[Section]
