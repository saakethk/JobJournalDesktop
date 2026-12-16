""" Models for sections of a resume """

from dataclasses import dataclass
from datetime import datetime

from ...memory import get_exp_types, ExpTypes
from ..bullets_gen import Bullet

@dataclass
class WorkItem:
    title: str
    company: str
    location: str
    start_date: datetime
    end_date: datetime
    bullets: list[Bullet]

@dataclass
class EducationItem:
    title: str
    degree_type: str
    start_date: datetime
    end_date: datetime
    relevant_courses: list[str]

@dataclass
class ProjectItem:
    title: str
    start_date: datetime
    end_date: datetime
    summary: str
    link: str

@dataclass
class SkillItem:
    title: str
    items: list[str]

@dataclass
class Section:
    title: str
    items: list[WorkItem | EducationItem | SkillItem]

@dataclass
class Header:
    name: str
    links: dict

@dataclass
class Resume:
    header: Header
    sections: list[Section]
